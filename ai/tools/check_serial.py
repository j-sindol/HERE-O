import serial, time, sys

port = sys.argv[1] if len(sys.argv) > 1 else "COM8"
baud = int(sys.argv[2]) if len(sys.argv) > 2 else 921600

print(f"포트 {port} @ {baud}baud 확인 중 (5초)...")
s = serial.Serial(port, baud, timeout=1)
t = time.time()
count = 0
while time.time() - t < 5:
    line = s.readline().decode("utf-8", errors="replace").strip()
    if line:
        print(repr(line))
        count += 1
s.close()
print(f"총 {count}줄 수신")
