from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from urllib.parse import urlparse
app = FastAPI(
    title="RepoLens API",
    description="AI-powered code intelligence platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "message": "Welcome to RepoLens!",
        "status": "Running"
    }

@app.get("/health")
def health():
    return {
        "status": "healthy"
    }  
class RepositoryRequest(BaseModel):
    repo_url: str


@app.post("/api/repositories/validate")
def validate_repository(request: RepositoryRequest):

    parsed_url = urlparse(request.repo_url)

    if parsed_url.netloc != "github.com":
        return {
            "valid": False,
            "message": "Please enter a valid GitHub repository URL"
        }

    return {
        "valid": True,
        "message": "GitHub repository URL accepted!",
        "repository_url": request.repo_url
    }