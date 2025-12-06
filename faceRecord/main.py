import cv2
import os
import numpy as np
import json

FACE_SIZE = 200
DEFAULT_BASE_DIR = "dataset"
MAPPING_FILE = "mapping.json"
LABELS_OUT = "labels.txt"
MODEL_OUT = "face_model.xml"

# ===========================
#   VARIABLES GLOBALES
# ===========================
_loaded_model = None
_loaded_mapping = None
_face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


# ===========================
#   AUXILIARES
# ===========================
def augment_image(image):
    return [
        image,
        cv2.flip(image, 1),
        cv2.GaussianBlur(image, (5, 5), 0)
    ]


def model_is_trained(model):
    """Test predict() porque getLabels() está bug en OpenCV 4.11."""
    try:
        dummy = np.zeros((FACE_SIZE, FACE_SIZE), dtype=np.uint8)
        model.predict(dummy)
        return True
    except:
        return False


# ===========================
#   LECTURA DE LABELS.TXT
# ===========================
def load_labels_txt():
    """
    Lee labels.txt con formato:
       0:carlos
       1:ana
    Y devuelve un diccionario { "0": "carlos", "1": "ana" }
    """
    if not os.path.exists(LABELS_OUT):
        return {}

    mapping = {}
    with open(LABELS_OUT, "r", encoding="utf-8") as f:
        for line in f:
            if ":" in line:
                idx, name = line.strip().split(":", 1)
                mapping[str(idx)] = name

    return mapping


# ===========================
#   CARGAR MODELO
# ===========================
def load_model():
    model = cv2.face.LBPHFaceRecognizer_create()

    if os.path.exists(MODEL_OUT):
        try:
            model.read(MODEL_OUT)
            print("✅ Modelo cargado:", MODEL_OUT)

            if model_is_trained(model):
                print("✅ El modelo SÍ está entrenado")
            else:
                print("❌ El modelo NO está entrenado")

        except Exception as e:
            print("❌ Error al cargar modelo:", e)
    else:
        print("⚠ No existe modelo entrenado aún.")

    return model


# ===========================
#   ENTRENAMIENTO
# ===========================
def train_model():

    faces = []
    labels = []
    folder_names = sorted(os.listdir(DEFAULT_BASE_DIR))

    folder_ids = {}
    current_id = 0

    # recorrer carpetas
    for folder_name in folder_names:
        folder_path = os.path.join(DEFAULT_BASE_DIR, folder_name)
        if not os.path.isdir(folder_path):
            continue

        folder_ids[current_id] = folder_name  # <-- lo que se guardará

        for img_name in os.listdir(folder_path):
            img_path = os.path.join(folder_path, img_name)

            img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue

            img = cv2.resize(img, (FACE_SIZE, FACE_SIZE))

            for aug in augment_image(img):
                faces.append(aug)
                labels.append(current_id)

        current_id += 1

    # entrenar
    model = cv2.face.LBPHFaceRecognizer_create()
    model.train(faces, np.array(labels))
    model.write(MODEL_OUT)

    print("✅ Modelo entrenado:", MODEL_OUT)

    # guardar labels.txt
    with open(LABELS_OUT, "w", encoding="utf-8") as f:
        for idx in folder_ids:
            f.write(f"{idx}:{folder_ids[idx]}\n")

    print("📌 Labels guardados en labels.txt")

    return model


# ===========================
#   PREDICCIÓN
# ===========================
def predict_face(model, face_img):

    if not model_is_trained(model):
        print("❌ Modelo no entrenado.")
        return None, None

    face_gray = cv2.cvtColor(face_img, cv2.COLOR_BGR2GRAY)
    face_gray = cv2.resize(face_gray, (FACE_SIZE, FACE_SIZE))

    return model.predict(face_gray)


# ===========================
#   CÁMARA LOCAL
# ===========================
def main():

    model = load_model()
    if not model_is_trained(model):
        print("⚠ Entrena antes con train_model().")
        return

    mapping = load_labels_txt()

    cap = cv2.VideoCapture(0)
    print("🎥 Cámara lista (ESC para salir).")

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = _face_cascade.detectMultiScale(gray, 1.2, 5)

        for (x, y, w, h) in faces:
            crop = frame[y:y+h, x:x+w]
            label, conf = predict_face(model, crop)

            name = mapping.get(str(label), "DESCONOCIDO")

            cv2.putText(frame, f"{name} ({conf:.1f})", (x, y-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0,255,0), 2)
            cv2.rectangle(frame, (x,y),(x+w,y+h),(0,255,0),2)

        cv2.imshow("Reconocimiento", frame)
        if cv2.waitKey(1) & 0xFF == 27:
            break

    cap.release()
    cv2.destroyAllWindows()


# ===========================
#   MICRO-SERVICIO (FastAPI)
# ===========================
def process_frame_with_logger(frame, log_event):
    global _loaded_model, _loaded_mapping, _face_cascade

    try:
        # ----- cargar modelo -----
        if _loaded_model is None:
            if os.path.exists(MODEL_OUT):
                _loaded_model = cv2.face.LBPHFaceRecognizer_create()
                _loaded_model.read(MODEL_OUT)
                log_event("Modelo LBPH cargado")
            else:
                log_event("⚠ No existe modelo entrenado")
                return frame

        # ----- cargar mapping (labels.txt primero) -----
        if _loaded_mapping is None:
            mapping_txt = load_labels_txt()
            if mapping_txt:
                _loaded_mapping = mapping_txt
                log_event("Labels cargados desde labels.txt")
            elif os.path.exists(MAPPING_FILE):
                with open(MAPPING_FILE, "r") as f:
                    _loaded_mapping = json.load(f)
                log_event("Mapping cargado desde mapping.json")
            else:
                log_event("⚠ No existe labels.txt ni mapping.json")
                return frame

        # ----- detectar rostros -----
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = _face_cascade.detectMultiScale(gray, 1.3, 5)

        for (x, y, w, h) in faces:
            roi_gray = gray[y:y+h, x:x+w]
            if roi_gray.size == 0:
                continue

            face_resized = cv2.resize(roi_gray, (FACE_SIZE, FACE_SIZE))

            try:
                label, confidence = _loaded_model.predict(face_resized)
                name = _loaded_mapping.get(str(label), "Desconocido")

                text = f"{name} ({confidence:.1f})"
                color = (0,255,0)
                log_event(f"Reconocido: {name} | conf={confidence:.2f}")

            except Exception as e:
                text = "No reconocido"
                color = (0,0,255)
                log_event(f"Error predict: {str(e)}", "warning")

            cv2.rectangle(frame, (x,y),(x+w,y+h),color,2)
            cv2.putText(frame, text, (x,y-10),
                        cv2.FONT_HERSHEY_SIMPLEX,0.75,color,2)

        return frame

    except Exception as e:
        log_event(f"Error en process_frame_with_logger: {str(e)}", "error")
        return frame


if __name__ == "__main__":
    main()
