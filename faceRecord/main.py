# microservicio/main.py
import cv2
import numpy as np
import time
import mediapipe as mp
import json
import os

from database import registrar_acceso, registrar_desconocido


# ======================================================
#               MEDIAPIPE – FACE MESH
# ======================================================
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(static_image_mode=False, max_num_faces=1)


# ======================================================
#        FUNCIONES AUXILIARES PARA EL MODELO LBPH
# ======================================================

def model_is_trained(model):
    """Verifica si el modelo LBPH está entrenado."""
    try:
        labels = model.getLabels()  # Si está vacío, lanza excepción
        return len(labels) > 0
    except:
        return False


# ======================================================
#           CARGAR MODELO SOLO UNA VEZ
# ======================================================

face_recognizer = cv2.face.LBPHFaceRecognizer_create()
model_path = "face_model.xml"

if os.path.exists(model_path):
    try:
        face_recognizer.read(model_path)
        print("✅ Modelo LBPH cargado desde face_model.xml")
    except Exception as e:
        print("❌ Error al cargar el modelo:", e)
else:
    print("⚠️ face_model.xml no existe. El sistema NO podrá reconocer hasta entrenar.")


# ======================================================
#                CARGA DE LABELS Y MAPPING
# ======================================================

def load_labels(filename='labels.txt'):
    if not os.path.exists(filename):
        print(f"⚠️ {filename} no existe. No se podrán mapear labels.")
        return {}

    labels = {}
    with open(filename, 'r') as f:
        for line in f.readlines():
            if ':' not in line:
                continue
            label, name = line.strip().split(':')
            labels[int(label)] = name
    return labels


def load_mapping(filename='mapping.json'):
    if not os.path.exists(filename):
        print(f"[WARNING] {filename} no existe. Usando labels directos.")
        return {}

    try:
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"[ERROR] No se pudo cargar {filename}: {e}")
        return {}


labels = load_labels()
mapping = load_mapping()


# ======================================================
#               DETECTOR DE CARAS HAAR
# ======================================================

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
)


# ======================================================
#                VARIABLES DEL SISTEMA
# ======================================================

last_marked = {}
unknown_frames = 0
last_unknown_time = 0

FACE_SIZE = 200
UNKNOWN_FRAMES_REQUIRED = 15
UNKNOWN_DELAY = 20  # segundos


# ======================================================
#                  FUNCIONES PRINCIPALES
# ======================================================

def get_face_direction(frame, face_landmarks):
    h, w, _ = frame.shape
    left_cheek = face_landmarks.landmark[234]
    right_cheek = face_landmarks.landmark[454]
    return "Entrando" if left_cheek.x * w < right_cheek.x * w else "Saliendo"


def get_real_id(label_name):
    """Convierte un label en ID real usando mapping.json"""
    try:
        return int(label_name)
    except:
        pass

    if label_name in mapping:
        try:
            return int(mapping[label_name])
        except:
            print(f"[WARNING] Mapping inválido para {label_name}")
            return None

    print(f"[WARNING] No se encontró ID real para label: {label_name}")
    return None


# ======================================================
#                 PROCESAMIENTO DEL FRAME
# ======================================================

def process_frame_with_logger(frame, log_event=None):
    global unknown_frames, last_unknown_time

    if log_event is None:
        log_event = lambda msg, level="info": print(f"[{level.upper()}] {msg}")

    # Si el modelo NO está entrenado → no ejecutar predict
    if not model_is_trained(face_recognizer):
        cv2.putText(frame, "Modelo no entrenado", (30, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        return frame

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 5)

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = face_mesh.process(rgb)
    direction = "NoDetectado"

    if result.multi_face_landmarks:
        direction = get_face_direction(frame, result.multi_face_landmarks[0])

    current_time = time.time()

    for (x, y, w, h) in faces:
        face = gray[y:y+h, x:x+w]
        face_resized = cv2.resize(face, (FACE_SIZE, FACE_SIZE))

        try:
            label, confidence = face_recognizer.predict(face_resized)
        except Exception as e:
            cv2.putText(frame, "ERROR: Modelo no entrenado", (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            print("❌ Error en predict:", e)
            return frame

        # ======================= RECONOCIDO =======================
        if confidence < 60:
            unknown_frames = 0

            if label in labels:
                label_name = labels[label]
                residente_id_real = get_real_id(label_name)

                if residente_id_real is not None:
                    nombre = f"ID: {residente_id_real}"
                else:
                    nombre = str(label_name)
            else:
                residente_id_real = None
                nombre = "Desconocido?"

            if residente_id_real is not None:
                if current_time - last_marked.get(residente_id_real, 0) > 60:
                    registrar_acceso(residente_id_real, direction)
                    last_marked[residente_id_real] = current_time
                    log_event(f"Acceso registrado: {residente_id_real} - {direction}", "success")

            cv2.putText(frame, nombre, (x, y - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)

        # ======================= DESCONOCIDO =======================
        else:
            unknown_frames += 1

            if unknown_frames >= UNKNOWN_FRAMES_REQUIRED:
                if current_time - last_unknown_time > UNKNOWN_DELAY:
                    registrar_desconocido(direction)
                    last_unknown_time = current_time
                    log_event(f"Persona desconocida detectada - {direction}", "warning")

                cv2.putText(frame, "Desconocido", (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
            else:
                cv2.putText(frame, "Analizando...", (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        cv2.rectangle(frame, (x, y), (x+w, y+h), (255, 0, 0), 2)

    return frame


def process_frame(frame):
    return process_frame_with_logger(frame, log_event=None)
