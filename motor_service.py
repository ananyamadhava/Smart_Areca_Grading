import socket
import sys
from signal import SIGINT, signal

from gpiozero import PWMOutputDevice

# --- CONFIGURATION ---
HOST = "127.0.0.1"
PORT = 65432
CONVEYOR_RPWM = 17
CONVEYOR_LPWM = 27
CONVEYOR_SPEED = 0.5

print("🔌 Initializing Conveyor Hardware...")
try:
    conveyor_rpwm = PWMOutputDevice(CONVEYOR_RPWM, frequency=1000)
    conveyor_lpwm = PWMOutputDevice(CONVEYOR_LPWM, frequency=1000)
    print("   -> Hardware Ready: Conveyor motor")
except Exception as error:
    print(f"❌ Hardware Error: {error}")
    sys.exit(1)


def conveyor_run():
    conveyor_lpwm.off()
    conveyor_rpwm.value = CONVEYOR_SPEED
    print("   [CONVEYOR] ON")


def conveyor_stop():
    conveyor_rpwm.off()
    conveyor_lpwm.off()
    print("   [CONVEYOR] OFF")


def handle_command(command):
    if command == "START":
        conveyor_run()
    elif command == "STOP":
        conveyor_stop()
    elif command == "EXIT":
        conveyor_stop()
        return False
    else:
        return None
    return True


def run_server():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen(1)
        print(f"🚀 Service Listening on {HOST}:{PORT}")

        connection, address = server.accept()
        with connection:
            print(f"✅ Logic Connected: {address}")
            pending = b""
            while True:
                data = connection.recv(1024)
                if not data:
                    break
                pending += data
                while b"\n" in pending:
                    raw_command, pending = pending.split(b"\n", 1)
                    command = raw_command.decode("utf-8").strip()
                    result = handle_command(command)
                    if result is None:
                        connection.sendall(b"ERR unknown command\n")
                    else:
                        connection.sendall(b"OK\n")
                        if not result:
                            return


def cleanup(signal_number=None, frame=None):
    print("\n⚠️ Emergency stop...")
    conveyor_stop()
    raise SystemExit(0)


signal(SIGINT, cleanup)

if __name__ == "__main__":
    try:
        run_server()
    finally:
        conveyor_stop()
        conveyor_rpwm.close()
        conveyor_lpwm.close()
