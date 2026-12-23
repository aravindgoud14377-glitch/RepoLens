import os
from pathlib import Path
from urllib.parse import urlparse, quote

import httpx

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


# ==========================================
# 1. ENVIRONMENT CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

if not GITHUB_TOKEN:
    raise RuntimeError(
        "GITHUB_TOKEN is missing. "
        "Please configure it in the project root .env file."
    )

GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {GITHUB_TOKEN}"
}


# ==========================================
# 2. FASTAPI INITIALIZATION
# ==========================================

app = FastAPI(
    title="RepoLens API",
    description="AI-powered code intelligence platform",
    version="1.0.0"
)


# ==========================================
# 3. CORS CONFIGURATION
# ==========================================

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


# ==========================================
# 4. PYDANTIC MODELS
# ==========================================

class RepositoryRequest(BaseModel):
    repo_url: str


class ReadFileRequest(BaseModel):
    repo_url: str
    file_path: str


# ==========================================
# 5. GITHUB API HELPER
# ==========================================

async def github_api_get(client, url):

    response = await client.get(
        url,
        headers=GITHUB_HEADERS
    )

    response.raise_for_status()

    return response


def handle_github_error(error):

    status_code = error.response.status_code

    if status_code == 403:
        raise HTTPException(
            status_code=403,
            detail=(
                "GitHub access forbidden. "
                "Check your token permissions or API rate limit."
            )
        )

    if status_code == 404:
        raise HTTPException(
            status_code=404,
            detail="GitHub resource not found."
        )

    raise HTTPException(
        status_code=status_code,
        detail="Unable to retrieve data from GitHub."
    )


# ==========================================
# 6. CODE LINE ANALYSIS
# ==========================================

def analyze_code_lines(content, filename):

    lines = content.splitlines()

    total_lines = len(lines)
    blank_lines = 0
    comment_lines = 0
    code_lines = 0
    todo_count = 0
    fixme_count = 0
    print_count = 0
    console_log_count = 0
    eval_count = 0
    pass_count = 0

    extension = (
        filename.rsplit(".", 1)[-1].lower()
        if "." in filename
        else ""
    )

    # Single-line comment styles
    comment_symbols = {
        "py": ["#"],
        "js": ["//"],
        "jsx": ["//"],
        "ts": ["//"],
        "tsx": ["//"],
        "java": ["//"],
        "cpp": ["//"],
        "c": ["//"],
        "go": ["//"],
        "rs": ["//"],
        "rb": ["#"],
        "sh": ["#"],
        "sql": ["--"],
        "yml": ["#"],
        "yaml": ["#"],
    }

    # Multi-line comment styles
    block_comments = {
        "js": ("/*", "*/"),
        "jsx": ("/*", "*/"),
        "ts": ("/*", "*/"),
        "tsx": ("/*", "*/"),
        "java": ("/*", "*/"),
        "cpp": ("/*", "*/"),
        "c": ("/*", "*/"),
        "css": ("/*", "*/"),
        "html": ("<!--", "-->"),
        "xml": ("<!--", "-->"),
        "sql": ("/*", "*/"),
    }

    single_symbols = comment_symbols.get(extension, [])
    block_style = block_comments.get(extension)

    inside_block_comment = False

    for line in lines:

        stripped_line = line.strip()
        upper_line = stripped_line.upper()

        if "TODO" in upper_line:
            todo_count += 1

        if "FIXME" in upper_line:
            fixme_count += 1

        # Detect potentially problematic patterns
        if extension == "py":
            if "print(" in stripped_line:
                print_count += 1

            if stripped_line == "pass":
                pass_count += 1

        if extension in ["js", "jsx", "ts", "tsx"]:
            if "console.log(" in stripped_line:
                console_log_count += 1

        if "eval(" in stripped_line:
            eval_count += 1

        if "PRINT" in upper_line:
            print_count += 1

        if "CONSOLE.LOG" in upper_line:
            console_log_count += 1

        if "EVAL" in upper_line:
            eval_count += 1

        if "PASS" in upper_line:
            pass_count += 1

        if not stripped_line:
            blank_lines += 1
            continue

        if inside_block_comment:

            comment_lines += 1

            if block_style[1] in stripped_line:
                inside_block_comment = False

            continue

        if block_style and stripped_line.startswith(block_style[0]):

            comment_lines += 1

            if block_style[1] not in stripped_line:
                inside_block_comment = True

            continue

        if any(stripped_line.startswith(symbol) for symbol in single_symbols):

            comment_lines += 1

        else:
            code_lines += 1

    return {
    "total_lines": total_lines,
    "code_lines": code_lines,
    "blank_lines": blank_lines,
    "comment_lines": comment_lines,
    "todo_count": todo_count,
    "fixme_count": fixme_count,
    "print_count": print_count,
    "console_log_count": console_log_count,
    "eval_count": eval_count,
    "pass_count": pass_count
}


def calculate_code_statistics(files):

    totals = {
        "total_lines": 0,
        "code_lines": 0,
        "blank_lines": 0,
        "comment_lines": 0,
        "todo_count": 0,
        "fixme_count": 0,
        "print_count": 0,
        "console_log_count": 0,
        "eval_count": 0,
        "pass_count": 0
    }

    analyzed_files = 0

    for file in files:

        stats = file.get("line_statistics")

        if stats:

            analyzed_files += 1

            for key in totals:
                totals[key] += stats.get(key, 0)

    totals["analyzed_files"] = analyzed_files

    return totals


# ==========================================
# 7. RECURSIVE REPOSITORY EXPLORATION
# ==========================================

async def explore_repository(client, owner, repo, path=""):

    api_url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/contents/{path}"
    )

    response = await github_api_get(client, api_url)

    contents = response.json()

    all_files = []

    ignored_directories = {
        "__pycache__",
        "node_modules",
        ".git",
        "venv",
        ".venv",
        "dist",
        "build"
    }

    ignored_extensions = {
        ".pyc",
        ".pyo",
        ".exe",
        ".dll",
        ".so",
        ".class",
        ".zip",
        ".pdf"
    }

    code_extensions = {
        ".py",
        ".java",
        ".cpp",
        ".c",
        ".js",
        ".jsx",
        ".ts",
        ".tsx"
    }

    for item in contents:

        name = item["name"]
        item_path = item["path"]

        # DIRECTORY HANDLING
        if item["type"] == "dir":

            if name in ignored_directories:
                continue

            nested_files = await explore_repository(
                client,
                owner,
                repo,
                item_path
            )

            all_files.extend(nested_files)

        # FILE HANDLING
        elif item["type"] == "file":

            extension = (
                "." + name.rsplit(".", 1)[-1].lower()
                if "." in name
                else ""
            )

            if extension in ignored_extensions:
                continue

            file_info = {
                "name": name,
                "path": item_path,
                "type": "file",
                "extension": extension
            }

            # Analyze source code files
            if extension in code_extensions:

                download_url = item.get("download_url")

                if download_url:

                    # Raw public file download:
                    # Do not send the GitHub API token here.
                    file_response = await client.get(download_url)

                    file_response.raise_for_status()

                    code_content = file_response.text

                    line_stats = analyze_code_lines(
                        code_content,
                        item_path
                    )

                    file_info["line_statistics"] = line_stats

            all_files.append(file_info)

    return all_files


# ==========================================
# 8. LANGUAGE DETECTION
# ==========================================

def detect_language(filename):

    extension = (
        "." + filename.rsplit(".", 1)[-1].lower()
        if "." in filename
        else ""
    )

    language_map = {
        ".py": "Python",
        ".java": "Java",
        ".cpp": "C++",
        ".c": "C",
        ".h": "C/C++ Header",
        ".js": "JavaScript",
        ".jsx": "React JSX",
        ".ts": "TypeScript",
        ".tsx": "React TypeScript",
        ".html": "HTML",
        ".css": "CSS",
        ".json": "JSON",
        ".md": "Markdown",
        ".sql": "SQL",
        ".go": "Go",
        ".rs": "Rust"
    }

    return language_map.get(extension, "Other")


# ==========================================
# 9. LANGUAGE STATISTICS
# ==========================================

def calculate_language_statistics(files):

    language_stats = {}

    for file in files:

        language = detect_language(file["name"])

        if language not in language_stats:
            language_stats[language] = 0

        language_stats[language] += 1

    return language_stats


# ==========================================
# 10. HOME API
# ==========================================

@app.get("/")
def home():

    return {
        "message": "Welcome to RepoLens!",
        "status": "Running"
    }


# ==========================================
# 11. HEALTH API
# ==========================================

@app.get("/health")
def health():

    return {
        "status": "healthy"
    }


# ==========================================
# 12. REPOSITORY VALIDATION API
# ==========================================

@app.post("/api/repositories/validate")
async def validate_repository(request: RepositoryRequest):

    parsed_url = urlparse(request.repo_url)

    if (
        parsed_url.scheme not in ["https", "http"]
        or parsed_url.hostname != "github.com"
    ):
        return {
            "valid": False,
            "message": "Please enter a valid GitHub URL"
        }

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) != 2 or not all(parts):
        return {
            "valid": False,
            "message": "Invalid repository URL format"
        }

    owner, repo = parts

    repo = repo.removesuffix(".git")

    github_api_url = (
        f"https://api.github.com/repos/{owner}/{repo}"
    )

    try:

        async with httpx.AsyncClient(timeout=10.0) as client:

            response = await github_api_get(
                client,
                github_api_url
            )

        data = response.json()

        return {
            "valid": True,
            "message": "GitHub repository exists!",
            "repository_name": data["full_name"],
            "description": data["description"],
            "stars": data["stargazers_count"],
            "language": data["language"]
        }

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out"
        )

    except httpx.HTTPStatusError as error:

        if error.response.status_code == 404:
            return {
                "valid": False,
                "message": "GitHub repository not found"
            }

        handle_github_error(error)

    except httpx.RequestError:

        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub"
        )


# ==========================================
# 13. REPOSITORY CONTENTS API
# ==========================================

@app.post("/api/repositories/contents")
async def get_repository_contents(request: RepositoryRequest):

    parsed_url = urlparse(request.repo_url)

    if (
        parsed_url.scheme not in ["https", "http"]
        or parsed_url.hostname != "github.com"
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub URL"
        )

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) != 2 or not all(parts):
        raise HTTPException(
            status_code=400,
            detail="Invalid repository URL format"
        )

    owner, repo = parts

    repo = repo.removesuffix(".git")

    github_api_url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/contents"
    )

    try:

        async with httpx.AsyncClient(timeout=10.0) as client:

            response = await github_api_get(
                client,
                github_api_url
            )

        contents = response.json()

        files = []

        for item in contents:

            files.append({
                "name": item["name"],
                "path": item["path"],
                "type": item["type"],
                "download_url": item["download_url"]
            })

        return {
            "repository": f"{owner}/{repo}",
            "total_items": len(files),
            "contents": files
        }

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out"
        )

    except httpx.HTTPStatusError as error:

        handle_github_error(error)

    except httpx.RequestError:

        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub"
        )


# ==========================================
# 14. REPOSITORY ANALYSIS API
# ==========================================

@app.post("/api/repositories/analyze")
async def analyze_repository(request: RepositoryRequest):

    parsed_url = urlparse(request.repo_url)

    if (
        parsed_url.scheme not in ["https", "http"]
        or parsed_url.hostname != "github.com"
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub URL"
        )

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) != 2 or not all(parts):
        raise HTTPException(
            status_code=400,
            detail="Invalid repository URL format"
        )

    owner, repo = parts

    repo = repo.removesuffix(".git")

    try:

        async with httpx.AsyncClient(timeout=60.0) as client:

            all_files = await explore_repository(
                client,
                owner,
                repo
            )

        language_stats = calculate_language_statistics(
            all_files
        )

        code_stats = calculate_code_statistics(
            all_files
        )

        return {
            "repository": f"{owner}/{repo}",
            "total_files": len(all_files),
            "language_statistics": language_stats,
            "code_statistics": code_stats,
            "files": all_files
        }

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out"
        )

    except httpx.HTTPStatusError as error:

        handle_github_error(error)

    except httpx.RequestError:

        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub"
        )


# ==========================================
# 15. READ REPOSITORY FILE API
# ==========================================

@app.post("/api/repositories/read-file")
async def read_repository_file(request: ReadFileRequest):

    parsed_url = urlparse(request.repo_url)

    if (
        parsed_url.scheme not in ["https", "http"]
        or parsed_url.hostname != "github.com"
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub URL"
        )

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) != 2 or not all(parts):
        raise HTTPException(
            status_code=400,
            detail="Invalid repository URL format"
        )

    if (
        not request.file_path.strip()
        or request.file_path.startswith("/")
        or ".." in request.file_path.split("/")
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid file path"
        )

    owner, repo = parts

    repo = repo.removesuffix(".git")

    encoded_file_path = quote(
        request.file_path,
        safe="/"
    )

    github_api_url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/contents/{encoded_file_path}"
    )

    try:

        async with httpx.AsyncClient(timeout=10.0) as client:

            # STEP 1: Retrieve file metadata.

            response = await github_api_get(
                client,
                github_api_url
            )

            file_data = response.json()

            # STEP 2: Verify requested path is a file.

            if (
                not isinstance(file_data, dict)
                or file_data.get("type") != "file"
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Requested path is not a file"
                )

            download_url = file_data.get("download_url")

            if not download_url:
                raise HTTPException(
                    status_code=400,
                    detail="File download URL is unavailable"
                )

            # STEP 3: Download actual file contents.
            # No API token is sent to the raw download URL.

            file_response = await client.get(download_url)

            file_response.raise_for_status()

            file_content = file_response.text

            # STEP 4: Calculate individual file statistics.

            line_statistics = analyze_code_lines(
                file_content,
                request.file_path
            )

            # STEP 5: Return file information.

            return {
                "repository": f"{owner}/{repo}",
                "filename": request.file_path,
                "content": file_content,
                "line_statistics": line_statistics
            }

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out"
        )

    except httpx.HTTPStatusError as error:

        handle_github_error(error)

    except httpx.RequestError:

        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub"
        )
    # TODO: Add login
# todo: Add authentication
# Todo: Improve validation

# FIXME: Fix API error
# fixme: Handle exceptions