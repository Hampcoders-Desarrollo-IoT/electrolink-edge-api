import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from database import Reading, RelayCommand

router = APIRouter(
    prefix="/api/electrolink",
    tags=["readings"]
)

class ESP32ReadingPayload(BaseModel):
    deviceId: str
    current: float
    voltage: float
    power: float
    relay: bool
    status: str
    timestamp: int  # Milliseconds since ESP32 boot

@router.post("/readings", status_code=status.HTTP_200_OK)
async def ingest_reading(payload: ESP32ReadingPayload):
    try:
        # Generate global UUID for this reading
        reading_uuid = str(uuid.uuid4())

        # Convert relative millis timestamp from ESP32 to absolute UTC DateTime
        # Since we don't know the exact boot time, we map the current receive time.
        # This is standard practice for edge gateways without real-time NTP sync on devices.
        utc_timestamp = datetime.now(timezone.utc)

        # Save to local SQLite database
        Reading.create(
            device_id=payload.deviceId,
            reading_id=reading_uuid,
            voltage=payload.voltage,
            current=payload.current,
            power=payload.power,
            relay=payload.relay,
            status=payload.status,
            timestamp=utc_timestamp,
            synced=False
        )

        # Check if there is a pending relay command locally that has not been executed yet
        pending_cmd = (RelayCommand
                       .select()
                       .where((RelayCommand.device_id == payload.deviceId) & (RelayCommand.executed == False))
                       .order_by(RelayCommand.created_at.asc())
                       .first())

        response_data = {"status": "success"}
        if pending_cmd:
            response_data["relayCommand"] = {
                "commandId": pending_cmd.command_id,
                "targetState": pending_cmd.target_state
            }

        return response_data

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save reading: {str(e)}"
        )
