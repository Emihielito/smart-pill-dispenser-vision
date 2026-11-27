import cv2
import requests
import numpy as np
import sqlite3
import os
from deepface import DeepFace

URL_ESP32 = "http://192.168.4.1/foto"
CARPETA_ROSTROS = "rostros"

def consultar_paciente(nombre):
    conn = sqlite3.connect("asilo.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, nombre, medicamento, dosis, horario FROM pacientes WHERE nombre = ?", (nombre,))
    paciente = cursor.fetchone()
    
    if paciente:
        cursor.execute("INSERT INTO historial (paciente_id) VALUES (?)", (paciente[0],))
        conn.commit()
    
    conn.close()
    return paciente

print("Conectando con ESP32-S3...")
print("Presiona [ESPACIO] para identificar rostro | [Q] para salir")

while True:
    try:
        resp = requests.get(URL_ESP32, timeout=3)
        img_array = np.frombuffer(resp.content, dtype=np.uint8)
        frame = cv2.imdecode(img_array, cv2.IMREAD_COLOR)

        if frame is None:
            continue

        cv2.imshow("Camara Dispensador ESP32-S3", frame)
        tecla = cv2.waitKey(1) & 0xFF

        if tecla == ord(' '):
            print("\nAnalizando rostro...")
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
                nombre_detectado = os.path.splitext(os.path.basename(ruta_match))[0].lower()
                
                datos = consultar_paciente(nombre_detectado)
                if datos:
                    print(f"=== PACIENTE IDENTIFICADO: {datos[1].upper()} ===")
                    print(f"Medicamento: {datos[2]} | Dosis: {datos[3]} | Horario: {datos[4]}")
                    print("-> Registro guardado en historial. Orden de dispensar lista.")
                else:
                    print(f"Rostro '{nombre_detectado}' reconocido, pero no tiene receta en asilo.db.")
            else:
                print("Rostro no reconocido en la base de datos.")

        elif tecla == ord('q'):
            break

    except requests.exceptions.RequestException:
        print("Sin conexión con el ESP32-S3. Verifica estar conectado al Wi-Fi 'Camara_ESP32'.")
        break

cv2.destroyAllWindows()