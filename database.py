from datetime import datetime
from peewee import SqliteDatabase, Model, AutoField, CharField, FloatField, BooleanField, DateTimeField
import config

db = SqliteDatabase(config.DATABASE_PATH)

class BaseModel(Model):
    class Meta:
        database = db

class Reading(BaseModel):
    id = AutoField()
    device_id = CharField(max_length=100)
    reading_id = CharField(max_length=50, unique=True)
    voltage = FloatField()
    current_acs = FloatField(default=0.0)
    current_ina = FloatField(default=0.0)
    power = FloatField()
    relay = BooleanField()
    status = CharField(max_length=50)
    timestamp = DateTimeField()  # Absolute UTC timestamp
    synced = BooleanField(default=False)
    created_at = DateTimeField(default=datetime.utcnow)

    class Meta:
        table_name = "readings"

class RelayCommand(BaseModel):
    id = AutoField()
    command_id = CharField(max_length=100, unique=True)
    device_id = CharField(max_length=100)
    target_state = CharField(max_length=20)  # "ON" or "OFF"
    executed = BooleanField(default=False)
    synced = BooleanField(default=False)
    created_at = DateTimeField(default=datetime.utcnow)

    class Meta:
        table_name = "relay_commands"

def _migrate_db():
    """Migra esquema SQLite de forma segura: agrega columnas si no existen."""
    import sqlite3
    conn = sqlite3.connect(config.DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(readings)")
    existing = {row[1] for row in cursor.fetchall()}

    # Migrar columna 'current' -> 'current_acs' si aun existe
    if 'current' in existing:
        if 'current_acs' not in existing:
            cursor.execute("ALTER TABLE readings ADD COLUMN current_acs REAL DEFAULT 0.0")
            cursor.execute("UPDATE readings SET current_acs = current")
        # Eliminar columna obsoleta 'current'
        cursor.execute("ALTER TABLE readings DROP COLUMN current")

    # Agregar columnas duales si faltan
    if 'current_acs' not in existing and 'current' not in existing:
        cursor.execute("ALTER TABLE readings ADD COLUMN current_acs REAL DEFAULT 0.0")
    if 'current_ina' not in existing:
        cursor.execute("ALTER TABLE readings ADD COLUMN current_ina REAL DEFAULT 0.0")

    conn.commit()
    conn.close()

def init_db():
    db.connect()
    _migrate_db()
    db.create_tables([Reading, RelayCommand], safe=True)
    db.close()
