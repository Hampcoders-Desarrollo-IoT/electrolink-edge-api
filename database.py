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
    current = FloatField()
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

def init_db():
    db.connect()
    db.create_tables([Reading, RelayCommand], safe=True)
    db.close()
