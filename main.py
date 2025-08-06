from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt
from pymongo import MongoClient
import face_recognition
import numpy as np
import shutil
import os
import pickle
import bson
from datetime import datetime, timedelta
app = FastAPI()
origins = [
    "http://localhost:8080",  # your frontend URL
    # Add others if needed
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,  # MUST NOT be "*"
    allow_credentials=True,  # REQUIRED when using cookies/auth headers
    allow_methods=["*"],
    allow_headers=["*"],
)

client = MongoClient("mongodb://localhost:27017/")
db = client["attendance_db"]
users_collection = db["users"]
students = db["students"]
SECRET_KEY = "23456765432123456sxcvbnnds"
ALGORITHM = "HS256"

def create_jwt(email: str):
    expire = datetime.utcnow() + timedelta(days=1)
    payload = {"sub": email, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

@app.post('/signup')
def signup(data: dict):
    email = data.get('email')
    password = data.get('password')
    name=data.get('name')
    if not email or not password or not name:
        raise HTTPException(status_code=400, detail="Email and password required.")
    if users_collection.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="User already exists.")
    token = create_jwt(email)    
    users_collection.insert_one({"email": email, "password": password,"name":name})
    return {"message": "Signup successful","token": token}

@app.post('/login')
def login(data: dict):
    email = data.get('email')
    password = data.get('password')
    if not email or not password:
        raise HTTPException(status_code=400, detail="Email and password required.")
    user = users_collection.find_one({"email": email})
    if not user or user.get("password") != password:
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    token = create_jwt(email)      
    return {"message": "Login successful","token":token}

def save_upload_file(upload_file: UploadFile, destination: str) -> str:
    with open(destination, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)
    return destination

@app.post("/register")
async def register(
    name: str = Form(...),
    roll_no: str = Form(...),
    photo: UploadFile = File(...),
    email:str = Form(...),
    department=Form(...)
):
    photo_path = f"photos/{roll_no}_{photo.filename}"
    os.makedirs("photos", exist_ok=True)
    save_upload_file(photo, photo_path)

    image = face_recognition.load_image_file(photo_path)
    encodings = face_recognition.face_encodings(image)
    if not encodings:
        os.remove(photo_path)
        raise HTTPException(status_code=400, detail="No face found in the uploaded photo.")
    face_encoding = encodings[0].tolist() 


    if students.find_one({"roll_no": roll_no}):
        os.remove(photo_path)
        raise HTTPException(status_code=400, detail=" Roll number already exists.")

    students.insert_one({
        "name": name,
        "roll_no": roll_no,
        "email":email,
        "department":department,
        "photo_path": photo_path,
        "face_encoding": face_encoding,
        "attendance": "absent"
    })
    return JSONResponse(content={"message": "Congratulations! you have been added in SMART ATTENDANCE SYSTEM."})

@app.post("/attendance")
async def attendance(photo: UploadFile = File(...)):
    photo_path = f"temp/{photo.filename}"
    os.makedirs("temp", exist_ok=True)
    save_upload_file(photo, photo_path)

    image = face_recognition.load_image_file(photo_path)
    encodings = face_recognition.face_encodings(image)
    if not encodings:
        os.remove(photo_path)
        raise HTTPException(status_code=400, detail="No face found in the uploaded photo.")
    face_encoding = encodings[0]

    
    for student in students.find():
        known_encoding = np.array(student["face_encoding"])
        distance = np.linalg.norm(known_encoding - face_encoding)
        if distance < 0.5:
            students.update_one({"_id": student["_id"]}, {"$set": {"attendance": "present"}})
            os.remove(photo_path)
            return JSONResponse(content={
    "message": f"Attendance marked for {student['name']} ({student['roll_no']})",
    "student": {
        "name": student["name"],
        "roll_no": student["roll_no"],
        "email": student["email"],
        "department": student["department"],
        "photo_path": student["photo_path"],
        "attendance": "present"
    }
})

    os.remove(photo_path)
    return JSONResponse(content={"message": "Face not recognized. Attendance not marked."})
