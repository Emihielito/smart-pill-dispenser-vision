from flask import Flask, render_template, request, jsonify, Response
import sqlite3
import requests
import os
import io
import csv
import asyncio
from datetime import datetime, timedelta
import cv2
import numpy as np
from deepface import DeepFace
import edge_tts

app = Flask(__name__)

# Cambia esta IP por la de tu ESP32-S3 en tu red Wi-Fi
#URL_ESP32 = "http://192.168.100.121/foto"
URL_ESP32 = "http://192.168.4.1/foto"
CARPETA_ROSTROS = "rostros"
DB_PATH = "asilo.db"
VOZ_NEURONAL = "es-MX-DaliaNeural"

os.makedirs(CARPETA_ROSTROS, exist_ok=True)


def limpiar_cache_deepface():
    for archivo in os.listdir(CARPETA_ROSTROS):
        if archivo.endswith(".pkl"):
            os.remove(os.path.join(CARPETA_ROSTROS, archivo))


def hay_rostros_registrados():
    extensiones = (".jpg", ".jpeg", ".png")
    return any(f.lower().endswith(extensiones) for f in os.listdir(CARPETA_ROSTROS))


def obtener_foto_esp32():
    resp = requests.get(URL_ESP32, timeout=3)
    resp.raise_for_status()
    return resp.content


async def generar_audio_edge(texto):
    comunicador = edge_tts.Communicate(texto, VOZ_NEURONAL)
    buffer = io.BytesIO()
    async for chunk in comunicador.stream():
        if chunk["type"] == "audio":
            buffer.write(chunk["data"])
    return buffer.getvalue()


@app.route("/")
def index():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, nombre, medicamento, dosis, horario, compartimento, intervalo_horas
        FROM pacientes ORDER BY id DESC
    """)
    pacientes = cursor.fetchall()

    cursor.execute("""
        SELECT p.nombre, p.medicamento, p.dosis, h.fecha_hora
        FROM historial h
        JOIN pacientes p ON h.paciente_id = p.id
        ORDER BY h.fecha_hora DESC LIMIT 15
    """)
    historial = cursor.fetchall()
    conn.close()
    return render_template("index.html", pacientes=pacientes, historial=historial)


@app.route("/foto_esp32")
def foto_esp32():
    try:
        return Response(obtener_foto_esp32(), mimetype="image/jpeg")
    except Exception:
        return "Sin conexión con ESP32", 503


@app.route("/hablar", methods=["POST"])
def hablar():
    datos = request.get_json(silent=True) or {}
    texto = datos.get("texto", "").strip()
    if not texto:
        return "Texto vacío", 400
    try:
        audio_bytes = asyncio.run(asyncio.wait_for(generar_audio_edge(texto), timeout=3.0))
        return Response(audio_bytes, mimetype="audio/mpeg")
    except Exception:
        return "Modo offline", 503


@app.route("/escanear", methods=["POST"])
def escanear():
    if not hay_rostros_registrados():
        msg = "No hay pacientes registrados todavía."
        return jsonify({"estado": "desconocido", "mensaje": msg, "mensaje_voz": msg})

    try:
        img_bytes = obtener_foto_esp32()
        img_array = np.frombuffer(img_bytes, dtype=np.uint8)
        frame = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
        cv2.imwrite("captura_temp.jpg", frame)

        resultados = DeepFace.find(
            img_path="captura_temp.jpg",
            db_path=CARPETA_ROSTROS,
            model_name="SFace",
            enforce_detection=False,
            silent=True
        )

        if len(resultados) > 0 and not resultados[0].empty:
            ruta_match = resultados[0].iloc[0]["identity"]
            id_texto = os.path.splitext(os.path.basename(ruta_match))[0]

            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            if id_texto.isdigit():
                cursor.execute("""
                    SELECT id, nombre, medicamento, dosis, horario, compartimento, intervalo_horas
                    FROM pacientes WHERE id = ?
                """, (int(id_texto),))
            else:
                cursor.execute("""
                    SELECT id, nombre, medicamento, dosis, horario, compartimento, intervalo_horas
                    FROM pacientes WHERE LOWER(nombre) = ?
                """, (id_texto.lower(),))

            paciente = cursor.fetchone()

            if not paciente:
                conn.close()
                msg = "Rostro detectado pero sin receta en la base de datos."
                return jsonify({"estado": "desconocido", "mensaje": msg, "mensaje_voz": msg})

            p_id, nombre, medicamento, dosis, horario, compartimento, intervalo = paciente
            ahora = datetime.now()

            cursor.execute("""
                SELECT fecha_hora FROM historial
                WHERE paciente_id = ?
                ORDER BY fecha_hora DESC LIMIT 1
            """, (p_id,))
            ultima = cursor.fetchone()

            if ultima:
                ultima_fecha = datetime.strptime(ultima[0], "%Y-%m-%d %H:%M:%S")
                proxima_dosis = ultima_fecha + timedelta(hours=intervalo)
                if ahora < proxima_dosis:
                    restante = proxima_dosis - ahora
                    horas = int(restante.total_seconds() // 3600)
                    minutos = int((restante.total_seconds() % 3600) // 60)
                    tiempo_txt = f"{horas} horas y {minutos} minutos" if horas > 0 else f"{minutos} minutos"

                    conn.close()
                    return jsonify({
                        "estado": "bloqueado",
                        "nombre": nombre,
                        "medicamento": medicamento,
                        "restante": tiempo_txt,
                        "mensaje_voz": f"Hola {nombre}, tu dosis de {medicamento} aún no está desbloqueada. Vuelve en {tiempo_txt}."
                    })

            ahora_str = ahora.strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute("INSERT INTO historial (paciente_id, fecha_hora) VALUES (?, ?)", (p_id, ahora_str))
            conn.commit()
            conn.close()

            return jsonify({
                "estado": "autorizado",
                "nombre": nombre,
                "medicamento": medicamento,
                "dosis": dosis,
                "horario": horario,
                "compartimento": compartimento,
                "mensaje_voz": f"Hola {nombre}, dispensando tu {medicamento}, {dosis}, del compartimento {compartimento}."
            })

        return jsonify({
            "estado": "desconocido",
            "mensaje": "Rostro no reconocido.",
            "mensaje_voz": "Rostro no reconocido. Por favor intenta de nuevo."
        })
    except Exception as e:
        return jsonify({
            "estado": "error",
            "mensaje": f"Error: {str(e)}",
            "mensaje_voz": "Ocurrió un error al conectar con la cámara."
        }), 500


@app.route("/registrar", methods=["POST"])
def registrar():
    nombre = request.form.get("nombre", "").strip()
    medicamento = request.form.get("medicamento", "").strip()
    dosis = request.form.get("dosis", "").strip()
    horario = request.form.get("horario", "").strip()
    compartimento = int(request.form.get("compartimento", 1))
    intervalo_horas = int(request.form.get("intervalo_horas", 8))

    if not all([nombre, medicamento, dosis, horario]):
        return jsonify({"ok": False, "mensaje": "Faltan datos del paciente."}), 400

    try:
        # 1. Primero tomamos la foto del ESP32 para asegurar que la cámara responde
        img_bytes = obtener_foto_esp32()

        # 2. Guardamos en SQLite y obtenemos su ID único
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO pacientes (nombre, medicamento, dosis, horario, compartimento, intervalo_horas)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (nombre, medicamento, dosis, horario, compartimento, intervalo_horas))
        nuevo_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # 3. Guardamos la foto con el ID (ej. rostros/1.jpg)
        ruta_foto = os.path.join(CARPETA_ROSTROS, f"{nuevo_id}.jpg")
        with open(ruta_foto, "wb") as f:
            f.write(img_bytes)

        limpiar_cache_deepface()

        return jsonify({
            "ok": True,
            "mensaje": f"Paciente '{nombre}' registrado correctamente.",
            "mensaje_voz": f"Paciente {nombre} registrado correctamente en el compartimento {compartimento}."
        })
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "mensaje": "Ya existe un paciente con ese nombre exacto."}), 400
    except Exception as e:
        return jsonify({"ok": False, "mensaje": f"Error al registrar: {str(e)}"}), 500


@app.route("/editar/<int:paciente_id>", methods=["POST"])
def editar(paciente_id):
    nombre = request.form.get("nombre", "").strip()
    medicamento = request.form.get("medicamento", "").strip()
    dosis = request.form.get("dosis", "").strip()
    horario = request.form.get("horario", "").strip()
    compartimento = int(request.form.get("compartimento", 1))
    intervalo_horas = int(request.form.get("intervalo_horas", 8))
    actualizar_foto = request.form.get("actualizar_foto") == "on"

    if not all([nombre, medicamento, dosis, horario]):
        return jsonify({"ok": False, "mensaje": "Faltan datos del paciente."}), 400

    try:
        if actualizar_foto:
            img_bytes = obtener_foto_esp32()
            ruta_foto = os.path.join(CARPETA_ROSTROS, f"{paciente_id}.jpg")
            with open(ruta_foto, "wb") as f:
                f.write(img_bytes)
            limpiar_cache_deepface()

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE pacientes
            SET nombre = ?, medicamento = ?, dosis = ?, horario = ?, compartimento = ?, intervalo_horas = ?
            WHERE id = ?
        """, (nombre, medicamento, dosis, horario, compartimento, intervalo_horas, paciente_id))
        conn.commit()
        conn.close()

        return jsonify({
            "ok": True,
            "mensaje": f"Datos de '{nombre}' actualizados.",
            "mensaje_voz": f"Datos de {nombre} actualizados correctamente."
        })
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "mensaje": "Ya existe otro paciente con ese nombre exacto."}), 400
    except Exception as e:
        return jsonify({"ok": False, "mensaje": f"Error al editar: {str(e)}"}), 500


@app.route("/eliminar/<int:paciente_id>", methods=["POST"])
def eliminar(paciente_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT nombre FROM pacientes WHERE id = ?", (paciente_id,))
    fila = cursor.fetchone()

    if fila:
        nombre = fila[0]
        cursor.execute("DELETE FROM historial WHERE paciente_id = ?", (paciente_id,))
        cursor.execute("DELETE FROM pacientes WHERE id = ?", (paciente_id,))
        conn.commit()

        # Borra la foto por ID (y por nombre por si había una vieja)
        for posible in (f"{paciente_id}.jpg", f"{nombre.lower()}.jpg"):
            ruta = os.path.join(CARPETA_ROSTROS, posible)
            if os.path.exists(ruta):
                os.remove(ruta)
        limpiar_cache_deepface()

    conn.close()
    return jsonify({"ok": True})


@app.route("/exportar_csv")
def exportar_csv():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.nombre, p.medicamento, p.dosis, p.compartimento, h.fecha_hora
        FROM historial h
        JOIN pacientes p ON h.paciente_id = p.id
        ORDER BY h.fecha_hora DESC
    """)
    filas = cursor.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Paciente", "Medicamento", "Dosis", "Compartimento", "Fecha y Hora"])
    writer.writerows(filas)

    return Response(
        output.getvalue().encode("utf-8-sig"),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=historial_entregas.csv"}
    )


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)