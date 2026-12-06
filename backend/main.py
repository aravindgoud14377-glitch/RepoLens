from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from urllib.parse import urlparse
from fastapi import HTTPException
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
async def validate_repository(request: RepositoryRequest):

    parsed_url = urlparse(request.repo_url)

    if parsed_url.netloc.lower() != "github.com":
        return {
            "valid": False,
            "message": "Please enter a valid GitHub repository URL"
        }

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) != 2 or not all(parts):
        return {
            "valid": False,
            "message": "Invalid repository URL format"
        }

    owner, repo = parts

    repo = repo.removesuffix(".git")

    github_api_url = f"https://api.github.com/repos/{owner}/{repo}"

    async with httpx.AsyncClient() as client:

        response = await client.get(github_api_url)

    if response.status_code == 200:

        data = response.json()

        return {
            "valid": True,
            "message": "GitHub repository exists!",
            "repository_name": data["full_name"],
            "description": data["description"],
            "stars": data["stargazers_count"],
            "language": data["language"]
        }

    elif response.status_code == 404:

        return {
            "valid": False,
            "message": "GitHub repository not found"
        }

    else:
        raise HTTPException(
            status_code=response.status_code,
            detail="Unable to verify repository with GitHub"
        )