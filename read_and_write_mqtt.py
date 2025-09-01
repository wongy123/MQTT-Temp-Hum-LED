import asyncio
from bleak import BleakScanner, BleakClient
import paho.mqtt.client as mqtt

# ----- CONFIG -----
TARGET_NAME_FRAGMENT = "Angus_Arduino"

# BLE characteristic UUIDs
TEMP_UUID = "19B10001-E8F2-537E-4F6C-D104768A1214"
HUM_UUID  = "19B10002-E8F2-537E-4F6C-D104768A1214"
LED_UUID  = "19B20001-E8F2-537E-4F6C-D104768A1214"

# MQTT
MQTT_BROKER = "3.25.57.29" # public IP
MQTT_PORT   = 1883
TOPIC_TEMP  = "temp"
TOPIC_HUM   = "hum" # humidity
TOPIC_LED   = "led"

# ----- Globals wired at runtime -----
mqtt_client = None

def make_notify_handlers():
    def handle_temp(sender, data):
        try:
            value = data.decode("utf-8")
            mqtt_client.publish(TOPIC_TEMP, value)
            print(f"\n[TEMP] Published {value}°C")
        except Exception as e:
            print(f"\n[TEMP decode error] {data!r} -> {e}")

    def handle_hum(sender, data):
        try:
            value = data.decode("utf-8")
            mqtt_client.publish(TOPIC_HUM, value)
            print(f"[HUM ] Published {value}%")
        except Exception as e:
            print(f"[HUM decode error] {data!r} -> {e}")
    return handle_temp, handle_hum

async def find_device_addr():
    print("Scanning for devices...")
    for d in await BleakScanner.discover(timeout=5.0):
        if d.name and TARGET_NAME_FRAGMENT in d.name:
            print(f"Found device: {d.name} ({d.address})")
            return d.address
    return None

async def ble_worker(addr: str, led_queue: asyncio.Queue):
    """Maintain one BLE connection: start temp/hum notifications and handle LED writes."""
    handle_temp, handle_hum = make_notify_handlers()

    async with BleakClient(addr) as client:
        if not client.is_connected:
            raise RuntimeError("Failed to connect BLE")

        print("[BLE] Connected")
        # Subscribe to notifications
        await client.start_notify(TEMP_UUID, handle_temp)
        await client.start_notify(HUM_UUID,  handle_hum)
        print("[BLE] Subscribed to temp & humidity")

        try:
            while True:
                # Wait for LED command from MQTT thread
                value = await led_queue.get()   # 0 or 1
                try:
                    await client.write_gatt_char(LED_UUID, bytes([value]), response=True)
                    print(f"[BLE] Sent byte to LED: {value}")
                except Exception as e:
                    print("[BLE] LED write failed:", e)
        finally:
            # Clean up notifications on exit
            try:
                await client.stop_notify(TEMP_UUID)
                await client.stop_notify(HUM_UUID)
            except Exception:
                pass
            print("[BLE] Disconnected")

def start_mqtt(loop: asyncio.AbstractEventLoop, led_queue: asyncio.Queue):
    """Start MQTT in a background thread; push LED commands into asyncio Queue."""
    def on_connect(client, userdata, flags, rc, properties=None):
        print("[MQTT] Connected, subscribing to", TOPIC_LED)
        client.subscribe(TOPIC_LED)

    def on_message(client, userdata, msg):
        text = msg.payload.decode(errors="ignore").strip().upper()
        print(f"\n[MQTT] Received {msg.topic} {text}")
        if text in ("1", "ON", "LED_ON"):
            asyncio.run_coroutine_threadsafe(led_queue.put(1), loop)
        elif text in ("0", "OFF", "LED_OFF"):
            asyncio.run_coroutine_threadsafe(led_queue.put(0), loop)
        else:
            print("[MQTT] Ignored payload; expected 0/1, ON/OFF, LED_ON/LED_OFF")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    client.loop_start()
    return client

async def main():
    addr = await find_device_addr()
    if not addr:
        raise SystemExit(f"No device found with name containing '{TARGET_NAME_FRAGMENT}'")

    # Create queue for LED commands (MQTT thread -> asyncio BLE task)
    led_queue: asyncio.Queue[int] = asyncio.Queue()

    # Start MQTT (runs in its own thread), pass it the asyncio loop + queue
    global mqtt_client
    loop = asyncio.get_running_loop()
    mqtt_client = start_mqtt(loop, led_queue)

    # Run BLE worker forever
    try:
        await ble_worker(addr, led_queue)
    except asyncio.CancelledError:
        pass
    finally:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nExiting…")