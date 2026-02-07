from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
import jwt
from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")

JWT_SECRET = os.environ.get('JWT_SECRET', 'your-super-secret-jwt-key')
JWT_ALGORITHM = "HS256"
security = HTTPBearer()

# Models
class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    name: str
    college: Optional[str] = None
    year: Optional[str] = None
    weekday_hours: Optional[int] = None
    weekend_hours: Optional[int] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    name: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserUpdate(BaseModel):
    name: Optional[str] = None
    college: Optional[str] = None
    year: Optional[str] = None
    weekday_hours: Optional[int] = None
    weekend_hours: Optional[int] = None

class Subject(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    name: str
    credits: int
    confidence: int  # 1-5
    strong_areas: List[str] = []
    weak_areas: List[str] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SubjectCreate(BaseModel):
    name: str
    credits: int
    confidence: int
    strong_areas: List[str] = []
    weak_areas: List[str] = []

class SubjectUpdate(BaseModel):
    name: Optional[str] = None
    credits: Optional[int] = None
    confidence: Optional[int] = None
    strong_areas: Optional[List[str]] = None
    weak_areas: Optional[List[str]] = None

class Task(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    subject_id: str
    subject_name: str
    title: str
    description: str
    date: str  # YYYY-MM-DD
    duration: int  # minutes
    cognitive_load: str  # High, Medium, Low
    completed: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class TaskCreate(BaseModel):
    subject_id: str
    subject_name: str
    title: str
    description: str
    date: str
    duration: int
    cognitive_load: str

class TaskUpdate(BaseModel):
    completed: Optional[bool] = None

class AIAdviceRequest(BaseModel):
    subjects: List[dict]
    current_progress: str

# Auth helpers
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_token(user_id: str, email: str) -> str:
    payload = {
        'user_id': user_id,
        'email': email,
        'exp': datetime.now(timezone.utc) + timedelta(days=30)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

# Auth endpoints
@api_router.post("/auth/signup")
async def signup(user_data: UserCreate):
    existing = await db.users.find_one({"email": user_data.email}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user = User(email=user_data.email, name=user_data.name)
    user_dict = user.model_dump()
    user_dict['password'] = hash_password(user_data.password)
    user_dict['created_at'] = user_dict['created_at'].isoformat()
    
    await db.users.insert_one(user_dict)
    
    token = create_token(user.id, user.email)
    return {"token": token, "user": user.model_dump()}

@api_router.post("/auth/login")
async def login(login_data: UserLogin):
    user_doc = await db.users.find_one({"email": login_data.email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not verify_password(login_data.password, user_doc['password']):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if isinstance(user_doc['created_at'], str):
        user_doc['created_at'] = datetime.fromisoformat(user_doc['created_at'])
    
    del user_doc['password']
    user = User(**user_doc)
    token = create_token(user.id, user.email)
    
    return {"token": token, "user": user.model_dump()}

# User endpoints
@api_router.get("/user/me")
async def get_current_user_data(current_user: dict = Depends(get_current_user)):
    user_doc = await db.users.find_one({"id": current_user['user_id']}, {"_id": 0, "password": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="User not found")
    
    if isinstance(user_doc.get('created_at'), str):
        user_doc['created_at'] = datetime.fromisoformat(user_doc['created_at'])
    
    return user_doc

@api_router.put("/user/me")
async def update_user(update_data: UserUpdate, current_user: dict = Depends(get_current_user)):
    update_dict = {k: v for k, v in update_data.model_dump().items() if v is not None}
    
    if update_dict:
        await db.users.update_one(
            {"id": current_user['user_id']},
            {"$set": update_dict}
        )
    
    user_doc = await db.users.find_one({"id": current_user['user_id']}, {"_id": 0, "password": 0})
    if isinstance(user_doc.get('created_at'), str):
        user_doc['created_at'] = datetime.fromisoformat(user_doc['created_at'])
    
    return user_doc

# Subject endpoints
@api_router.post("/subjects", response_model=Subject)
async def create_subject(subject_data: SubjectCreate, current_user: dict = Depends(get_current_user)):
    subject = Subject(user_id=current_user['user_id'], **subject_data.model_dump())
    subject_dict = subject.model_dump()
    subject_dict['created_at'] = subject_dict['created_at'].isoformat()
    
    await db.subjects.insert_one(subject_dict)
    return subject

@api_router.get("/subjects", response_model=List[Subject])
async def get_subjects(current_user: dict = Depends(get_current_user)):
    subjects = await db.subjects.find({"user_id": current_user['user_id']}, {"_id": 0}).to_list(1000)
    
    for subject in subjects:
        if isinstance(subject.get('created_at'), str):
            subject['created_at'] = datetime.fromisoformat(subject['created_at'])
    
    return subjects

@api_router.get("/subjects/{subject_id}", response_model=Subject)
async def get_subject(subject_id: str, current_user: dict = Depends(get_current_user)):
    subject = await db.subjects.find_one(
        {"id": subject_id, "user_id": current_user['user_id']},
        {"_id": 0}
    )
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    
    if isinstance(subject.get('created_at'), str):
        subject['created_at'] = datetime.fromisoformat(subject['created_at'])
    
    return subject

@api_router.put("/subjects/{subject_id}", response_model=Subject)
async def update_subject(
    subject_id: str,
    update_data: SubjectUpdate,
    current_user: dict = Depends(get_current_user)
):
    update_dict = {k: v for k, v in update_data.model_dump().items() if v is not None}
    
    if update_dict:
        result = await db.subjects.update_one(
            {"id": subject_id, "user_id": current_user['user_id']},
            {"$set": update_dict}
        )
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Subject not found")
    
    subject = await db.subjects.find_one(
        {"id": subject_id, "user_id": current_user['user_id']},
        {"_id": 0}
    )
    
    if isinstance(subject.get('created_at'), str):
        subject['created_at'] = datetime.fromisoformat(subject['created_at'])
    
    return subject

@api_router.delete("/subjects/{subject_id}")
async def delete_subject(subject_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.subjects.delete_one({"id": subject_id, "user_id": current_user['user_id']})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Subject not found")
    
    await db.tasks.delete_many({"subject_id": subject_id, "user_id": current_user['user_id']})
    return {"message": "Subject deleted"}

# Task endpoints
@api_router.post("/tasks", response_model=Task)
async def create_task(task_data: TaskCreate, current_user: dict = Depends(get_current_user)):
    task = Task(user_id=current_user['user_id'], **task_data.model_dump())
    task_dict = task.model_dump()
    task_dict['created_at'] = task_dict['created_at'].isoformat()
    
    await db.tasks.insert_one(task_dict)
    return task

@api_router.get("/tasks", response_model=List[Task])
async def get_tasks(date: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    query = {"user_id": current_user['user_id']}
    if date:
        query["date"] = date
    
    tasks = await db.tasks.find(query, {"_id": 0}).to_list(1000)
    
    for task in tasks:
        if isinstance(task.get('created_at'), str):
            task['created_at'] = datetime.fromisoformat(task['created_at'])
    
    return tasks

@api_router.put("/tasks/{task_id}", response_model=Task)
async def update_task(
    task_id: str,
    update_data: TaskUpdate,
    current_user: dict = Depends(get_current_user)
):
    update_dict = {k: v for k, v in update_data.model_dump().items() if v is not None}
    
    if update_dict:
        result = await db.tasks.update_one(
            {"id": task_id, "user_id": current_user['user_id']},
            {"$set": update_dict}
        )
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Task not found")
    
    task = await db.tasks.find_one(
        {"id": task_id, "user_id": current_user['user_id']},
        {"_id": 0}
    )
    
    if isinstance(task.get('created_at'), str):
        task['created_at'] = datetime.fromisoformat(task['created_at'])
    
    return task

@api_router.delete("/tasks/{task_id}")
async def delete_task(task_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.tasks.delete_one({"id": task_id, "user_id": current_user['user_id']})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted"}

# Schedule generation endpoint
@api_router.post("/schedule/generate")
async def generate_schedule(current_user: dict = Depends(get_current_user)):
    user_doc = await db.users.find_one({"id": current_user['user_id']}, {"_id": 0})
    subjects = await db.subjects.find({"user_id": current_user['user_id']}, {"_id": 0}).to_list(1000)
    
    if not subjects:
        raise HTTPException(status_code=400, detail="No subjects found. Please add subjects first.")
    
    weekday_hours = user_doc.get('weekday_hours', 3)
    weekend_hours = user_doc.get('weekend_hours', 5)
    
    # Adaptive scheduling logic: prioritize weak areas and high credits
    sorted_subjects = sorted(
        subjects,
        key=lambda s: (s['confidence'], -s['credits'])
    )
    
    # Generate tasks for the next 7 days
    tasks_to_create = []
    today = datetime.now(timezone.utc)
    
    for day_offset in range(7):
        current_date = today + timedelta(days=day_offset)
        date_str = current_date.strftime("%Y-%m-%d")
        is_weekend = current_date.weekday() >= 5
        available_hours = weekend_hours if is_weekend else weekday_hours
        available_minutes = available_hours * 60
        
        # Distribute time across subjects
        for subject in sorted_subjects:
            if available_minutes <= 0:
                break
            
            # Allocate more time to weak subjects
            time_multiplier = 1.5 if subject['confidence'] <= 2 else 1.0
            duration = min(int(60 * time_multiplier), available_minutes)
            
            # Determine cognitive load based on confidence
            if subject['confidence'] <= 2:
                cognitive_load = "High"
            elif subject['confidence'] == 3:
                cognitive_load = "Medium"
            else:
                cognitive_load = "Low"
            
            # Focus on weak areas if available
            focus_area = subject['weak_areas'][0] if subject['weak_areas'] else "General study"
            
            task = Task(
                user_id=current_user['user_id'],
                subject_id=subject['id'],
                subject_name=subject['name'],
                title=f"Study {subject['name']}" + (f" - {focus_area}" if focus_area != "General study" else ""),
                description=f"Focus on {focus_area}. Build your confidence in this area.",
                date=date_str,
                duration=duration,
                cognitive_load=cognitive_load,
                completed=False
            )
            
            task_dict = task.model_dump()
            task_dict['created_at'] = task_dict['created_at'].isoformat()
            tasks_to_create.append(task_dict)
            
            available_minutes -= duration
    
    # Clear existing future tasks and insert new ones
    await db.tasks.delete_many({
        "user_id": current_user['user_id'],
        "date": {"$gte": today.strftime("%Y-%m-%d")}
    })
    
    if tasks_to_create:
        await db.tasks.insert_many(tasks_to_create)
    
    return {"message": "Schedule generated successfully", "tasks_created": len(tasks_to_create)}

# AI advice endpoint
@api_router.post("/ai/advice")
async def get_ai_advice(request: AIAdviceRequest, current_user: dict = Depends(get_current_user)):
    try:
        emergent_key = os.environ.get('EMERGENT_LLM_KEY')
        
        # Prepare context for Claude
        subjects_text = "\n".join([
            f"- {s['name']}: Confidence {s['confidence']}/5, Credits: {s['credits']}, "
            f"Weak areas: {', '.join(s.get('weak_areas', []))} "
            f"Strong areas: {', '.join(s.get('strong_areas', []))}"
            for s in request.subjects
        ])
        
        prompt = f"""You are a study advisor for an engineering student. Based on their current progress, provide specific, actionable study advice.

Subjects:
{subjects_text}

Current Progress: {request.current_progress}

Provide:
1. Top 3 immediate next steps (be specific about topics/concepts)
2. One motivational insight
3. A suggested prerequisite topic to review if needed

Keep it concise and actionable."""
        
        chat = LlmChat(
            api_key=emergent_key,
            session_id=f"advice_{current_user['user_id']}_{datetime.now(timezone.utc).timestamp()}",
            system_message="You are an expert study advisor for engineering students. Provide specific, actionable advice."
        )
        
        chat.with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        return {"advice": response}
    except Exception as e:
        logging.error(f"AI advice error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate advice: {str(e)}")

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()