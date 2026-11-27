import sqlite3

conn = sqlite3.connect("asilo.db")
cursor = conn.cursor()

# Tabla de pacientes
cursor.execute("""
CREATE TABLE IF NOT EXISTS pacientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT UNIQUE NOT NULL,
    medicamento TEXT NOT NULL,
    dosis TEXT NOT NULL,
    horario TEXT NOT NULL
)
""")

# Tabla de historial de entregas
cursor.execute("""
CREATE TABLE IF NOT EXISTS historial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    paciente_id INTEGER,
    fecha_hora DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(paciente_id) REFERENCES pacientes(id)
)
""")

# Pacientes de prueba (cambia o agrega los nombres según tus fotos en /rostros)
pacientes_prueba = [
    ("emiliano", "Paracetamol 500mg", "1 tableta", "08:00, 20:00"),
    ("maria", "Metformina 850mg", "1 tableta", "09:00, 21:00")
]

cursor.executemany("""
INSERT OR IGNORE INTO pacientes (nombre, medicamento, dosis, horario)
VALUES (?, ?, ?, ?)
""", pacientes_prueba)

conn.commit()
conn.close()
print("Base de datos 'asilo.db' creada correctamente.")
