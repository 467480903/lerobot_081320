"""Camera simulator: TCP server on port 9003 that sends a 640x400 image.

The image is a white background with a single black dot at the centre.
Frame is JPEG-encoded and length-prefixed (4-byte big-endian).

Protocol:
    Client sends `get\n` -> server replies <4-byte length><JPEG bytes>
"""

import socket
import struct
import threading

import cv2
import numpy as np

HOST = "0.0.0.0"
PORT = 9004
WIDTH = 640
HEIGHT = 400


def make_frame() -> bytes:
    """Return a JPEG-encoded white image with a black dot at the centre."""
    img = np.full((HEIGHT, WIDTH, 3), 255, dtype=np.uint8)
    cv2.circle(img, (WIDTH // 2, HEIGHT // 2), radius=4, color=(0, 0, 0), thickness=-1)
    ok, jpg = cv2.imencode(".jpg", img)
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return jpg.tobytes()


def handle_client(conn: socket.socket, addr):
    print(f"[cam_sim] client connected from {addr}")
    try:
        with conn:
            while True:
                data = conn.recv(1024)
                if not data:
                    break
                if b"get" in data:
                    jpg = make_frame()
                    conn.sendall(struct.pack(">I", len(jpg)) + jpg)
    except ConnectionError:
        pass
    finally:
        print(f"[cam_sim] client disconnected: {addr}")


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((HOST, PORT))
        srv.listen(4)
        print(f"[cam_sim] listening on {HOST}:{PORT}  ({WIDTH}x{HEIGHT}, white bg + black dot)")
        try:
            while True:
                conn, addr = srv.accept()
                threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
        except KeyboardInterrupt:
            print("\n[cam_sim] shutting down")


if __name__ == "__main__":
    main()
