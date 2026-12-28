import json
import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote, urlparse
import tempfile
import zipfile
import io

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
    "Authorization": f"Bearer {GITHUB_TOKEN}",
}


# ==========================================
# 2. SEMGREP STATIC ANALYSIS
# ==========================================

def test_semgrep():
    """Run Semgrep against the local RepoLens project and return its JSON."""

    semgrep_executable = shutil.which("semgrep")

    if not semgrep_executable:
        raise RuntimeError(
            "Semgrep was not found. Activate the project virtual "
            "environment and install Semgrep."
        )

    command = [
        semgrep_executable,
        "scan",
        "--config", "p/python",
        "--config", "p/javascript",
        "--metrics=off",
        "--json",
        ".",
    ]

    try:
        result = subprocess.run(
            command,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Semgrep scan timed out after 120 seconds.") from error
    except OSError as error:
        raise RuntimeError(f"Unable to start Semgrep: {error}") from error

    # Semgrep commonly returns:
    # 0 = scan completed without findings
    # 1 = scan completed with findings
    # Other values generally indicate a scan/command error.
    if result.returncode not in (0, 1):
        raise RuntimeError(
            "Semgrep scan failed.\n"
            f"Exit code: {result.returncode}\n"
            f"Details: {result.stderr}"
        )

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Semgrep did not return valid JSON. Details: {result.stderr}"
        ) from error


def format_semgrep_findings(scan_data):
    """Convert Semgrep's raw JSON findings into a smaller API-friendly list."""

    findings = []

    for finding in scan_data.get("results", []):
        extra = finding.get("extra", {})
        start = finding.get("start", {})

        findings.append({
            "rule_id": finding.get("check_id", "Unknown rule"),
            "filename": finding.get("path", "Unknown file"),
            "line": start.get("line"),
            "severity": extra.get("severity", "INFO"),
            "message": extra.get("message", "No description provided."),
        })

    return findings


# ==========================================
# 3. FASTAPI INITIALIZATION
# ==========================================

app = FastAPI(
    title="RepoLens API",
    description="AI-powered code intelligence platform",
    version="1.0.0",
)


# ==========================================
# 4. CORS CONFIGURATION
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# 5. PYDANTIC MODELS
# ==========================================

class RepositoryRequest(BaseModel):
    repo_url: str

class SecurityScanRequest(BaseModel):
    repo_url: str
class ReadFileRequest(BaseModel):
    repo_url: str
    file_path: str
class AIReviewRequest(BaseModel):
    filename: str
    code: str

# ==========================================
# 6. GITHUB API HELPERS
# ==========================================

async def github_api_get(client, url):
    response = await client.get(url, headers=GITHUB_HEADERS)
    response.raise_for_status()
    return response


def handle_github_error(error):
    status_code = error.response.status_code

    if status_code == 403:
        raise HTTPException(
            status_code=403,
            detail=(
                "GitHub access forbidden. Check your token permissions "
                "or API rate limit."
            ),
        )

    if status_code == 404:
        raise HTTPException(
            status_code=404,
            detail="GitHub resource not found.",
        )

    raise HTTPException(
        status_code=status_code,
        detail="Unable to retrieve data from GitHub.",
    )


def parse_github_repo_url(repo_url):
    """Validate a GitHub repository URL and return owner and repo."""

    parsed_url = urlparse(repo_url)

    if (
        parsed_url.scheme not in ("https", "http")
        or parsed_url.hostname != "github.com"
    ):
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid GitHub repository URL.",
        )

    parts = parsed_url.path.strip("/").split("/")

    if len(parts) != 2 or not all(parts):
        raise HTTPException(
            status_code=400,
            detail="Invalid repository URL format. Expected owner/repository.",
        )

    owner, repo = parts
    repo = repo.removesuffix(".git")

    if not owner or not repo:
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub repository URL.",
        )

    return owner, repo
async def download_github_repository(client, owner, repo):

    archive_url = f"https://api.github.com/repos/{owner}/{repo}/zipball"

    temp_dir = tempfile.mkdtemp(prefix="repolens_")

    try:
        # 1. Download archive with a size limit
        archive_data = bytearray()
        max_archive_size = 25 * 1024 * 1024  # 25 MB

        async with client.stream(
            "GET",
            archive_url,
            headers=GITHUB_HEADERS,
            follow_redirects=True
        ) as response:

            response.raise_for_status()

            async for chunk in response.aiter_bytes():
                archive_data.extend(chunk)

                if len(archive_data) > max_archive_size:
                    raise ValueError("Repository archive exceeds 25 MB limit")

        # 2. Open ZIP archive
        with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:

            members = archive.infolist()

            if len(members) > 2000:
                raise ValueError("Repository contains too many files")

            total_size = sum(member.file_size for member in members)

            if total_size > 100 * 1024 * 1024:
                raise ValueError("Extracted repository exceeds 100 MB")

            # 3. Validate archive paths
            root = os.path.realpath(temp_dir)

            for member in members:

                if member.is_dir():
                    continue

                if member.flag_bits & 0x1:
                    raise ValueError("Encrypted archive files are not allowed")

                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("Symbolic links are not allowed")

                extracted_path = os.path.realpath(
                    os.path.join(root, member.filename)
                )

                if not extracted_path.startswith(root + os.sep):
                    raise ValueError("Unsafe archive path detected")

            # 4. Extract validated files
            archive.extractall(temp_dir)

        # 5. Locate extracted repository folder
        extracted_items = os.listdir(temp_dir)

        if len(extracted_items) != 1:
            raise ValueError("Unexpected repository archive structure")

        repository_path = os.path.join(
            temp_dir,
            extracted_items[0]
        )

        if not os.path.isdir(repository_path):
            raise ValueError("Invalid repository archive")

        return temp_dir, repository_path

    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
def scan_repository_with_semgrep(repository_path):

    semgrep_path = shutil.which("semgrep")

    if not semgrep_path:
        raise RuntimeError("Semgrep is not installed or not available in PATH")

    result = subprocess.run(
        [
            semgrep_path,
            "scan",
            "--config", "p/python",
            "--config", "p/javascript",
            "--metrics=off",
            "--json",
            "."
        ],
        cwd=repository_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120
    )

    if result.returncode not in [0, 1]:
        raise RuntimeError(
            f"Semgrep scan failed: {result.stderr}"
        )

    scan_data = json.loads(result.stdout)

    return scan_data
async def generate_ai_response(prompt: str):

    ollama_url = "http://localhost:11434/api/generate"

    payload = {
        "model": "qwen2.5-coder:3b",
        "prompt": prompt,
        "stream": False
    }

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:

            response = await client.post(
                ollama_url,
                json=payload
            )

            response.raise_for_status()

            result = response.json()

            return result["response"]

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="AI model response timed out"
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to Ollama"
        )    
# ==========================================
# 7. CODE LINE AND QUALITY ANALYSIS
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

        # Basic heuristic pattern counts. These are not proof of vulnerabilities.
        if extension == "py":
            if "print(" in stripped_line:
                print_count += 1
            if stripped_line == "pass":
                pass_count += 1

        if extension in ("js", "jsx", "ts", "tsx"):
            if "console.log(" in stripped_line:
                console_log_count += 1

        if "eval(" in stripped_line:
            eval_count += 1

        if not stripped_line:
            blank_lines += 1
            continue

        if inside_block_comment:
            comment_lines += 1
            if block_style and block_style[1] in stripped_line:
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
        "pass_count": pass_count,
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
        "pass_count": 0,
    }

    analyzed_files = 0

    for file_info in files:
        stats = file_info.get("line_statistics")

        if stats:
            analyzed_files += 1
            for key in totals:
                totals[key] += stats.get(key, 0)

    totals["analyzed_files"] = analyzed_files
    return totals


# ==========================================
# 8. RECURSIVE REPOSITORY EXPLORATION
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
        "build",
    }

    ignored_extensions = {
        ".pyc",
        ".pyo",
        ".exe",
        ".dll",
        ".so",
        ".class",
        ".zip",
        ".pdf",
    }

    code_extensions = {
        ".py",
        ".java",
        ".cpp",
        ".c",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
    }

    for item in contents:
        name = item["name"]
        item_path = item["path"]

        if item["type"] == "dir":
            if name in ignored_directories:
                continue

            nested_files = await explore_repository(
                client,
                owner,
                repo,
                item_path,
            )
            all_files.extend(nested_files)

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
                "extension": extension,
            }

            if extension in code_extensions:
                download_url = item.get("download_url")

                if download_url:
                    # This is a public raw-file URL. Do not send the API token.
                    file_response = await client.get(download_url)
                    file_response.raise_for_status()

                    code_content = file_response.text
                    file_info["line_statistics"] = analyze_code_lines(
                        code_content,
                        item_path,
                    )

            all_files.append(file_info)

    return all_files


# ==========================================
# 9. LANGUAGE DETECTION AND STATISTICS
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
        ".rs": "Rust",
    }

    return language_map.get(extension, "Other")


def calculate_language_statistics(files):
    language_stats = {}

    for file_info in files:
        language = detect_language(file_info["name"])
        language_stats[language] = language_stats.get(language, 0) + 1

    return language_stats


# ==========================================
# 10. HOME AND HEALTH APIs
# ==========================================

@app.get("/")
def home():
    return {
        "message": "Welcome to RepoLens!",
        "status": "Running",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


# ==========================================
# 11. REPOSITORY VALIDATION API
# ==========================================

@app.post("/api/repositories/validate")
async def validate_repository(request: RepositoryRequest):
    owner, repo = parse_github_repo_url(request.repo_url)

    github_api_url = (
        f"https://api.github.com/repos/{owner}/{repo}"
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await github_api_get(client, github_api_url)

        data = response.json()

        return {
            "valid": True,
            "message": "GitHub repository exists!",
            "repository_name": data["full_name"],
            "description": data["description"],
            "stars": data["stargazers_count"],
            "language": data["language"],
        }

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out.",
        )

    except httpx.HTTPStatusError as error:
        if error.response.status_code == 404:
            return {
                "valid": False,
                "message": "GitHub repository not found.",
            }
        handle_github_error(error)

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub.",
        )


# ==========================================
# 12. REPOSITORY CONTENTS API
# ==========================================

@app.post("/api/repositories/contents")
async def get_repository_contents(request: RepositoryRequest):
    owner, repo = parse_github_repo_url(request.repo_url)

    github_api_url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/contents"
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await github_api_get(client, github_api_url)

        contents = response.json()

        files = [
            {
                "name": item["name"],
                "path": item["path"],
                "type": item["type"],
                "download_url": item.get("download_url"),
            }
            for item in contents
        ]

        return {
            "repository": f"{owner}/{repo}",
            "total_items": len(files),
            "contents": files,
        }

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out.",
        )

    except httpx.HTTPStatusError as error:
        handle_github_error(error)

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub.",
        )


# ==========================================
# 13. REPOSITORY ANALYSIS API
# ==========================================

@app.post("/api/repositories/analyze")
async def analyze_repository(request: RepositoryRequest):
    owner, repo = parse_github_repo_url(request.repo_url)

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            all_files = await explore_repository(
                client,
                owner,
                repo,
            )

        language_stats = calculate_language_statistics(all_files)
        code_stats = calculate_code_statistics(all_files)

        return {
            "repository": f"{owner}/{repo}",
            "total_files": len(all_files),
            "language_statistics": language_stats,
            "code_statistics": code_stats,
            "files": all_files,
        }

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out.",
        )

    except httpx.HTTPStatusError as error:
        handle_github_error(error)

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub.",
        )


# ==========================================
# 14. READ REPOSITORY FILE API
# ==========================================

@app.post("/api/repositories/read-file")
async def read_repository_file(request: ReadFileRequest):
    owner, repo = parse_github_repo_url(request.repo_url)

    if (
        not request.file_path.strip()
        or request.file_path.startswith("/")
        or ".." in request.file_path.split("/")
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid file path.",
        )

    encoded_file_path = quote(request.file_path, safe="/")

    github_api_url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/contents/{encoded_file_path}"
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Step 1: Retrieve file metadata from GitHub.
            response = await github_api_get(client, github_api_url)
            file_data = response.json()

            if (
                not isinstance(file_data, dict)
                or file_data.get("type") != "file"
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Requested path is not a file.",
                )

            download_url = file_data.get("download_url")

            if not download_url:
                raise HTTPException(
                    status_code=400,
                    detail="File download URL is unavailable.",
                )

            # Step 2: Download file contents without sending the API token.
            file_response = await client.get(download_url)
            file_response.raise_for_status()

            file_content = file_response.text
            line_statistics = analyze_code_lines(
                file_content,
                request.file_path,
            )

            return {
                "repository": f"{owner}/{repo}",
                "filename": request.file_path,
                "content": file_content,
                "line_statistics": line_statistics,
            }

    except HTTPException:
        raise

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="GitHub API request timed out.",
        )

    except httpx.HTTPStatusError as error:
        handle_github_error(error)

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to GitHub.",
        )
@app.post("/api/repositories/security-scan")
async def security_scan_repository(request: SecurityScanRequest):

    temp_dir = None

    try:
        # Step 1: Parse GitHub repository URL
        owner, repo = parse_github_repo_url(request.repo_url)

        # Step 2: Download repository
        async with httpx.AsyncClient(timeout=30.0) as client:
            temp_dir, repository_path = await download_github_repository(
                client,
                owner,
                repo
            )

        # Step 3: Run Semgrep
        scan_data = scan_repository_with_semgrep(repository_path)

        # Step 4: Format findings
        findings = format_semgrep_findings(scan_data)

        # Step 5: Return results
        return {
            "repository": f"{owner}/{repo}",
            "total_findings": len(findings),
            "findings": findings,
            "scan_errors": scan_data.get("errors", [])
        }
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="Security scan timed out"
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Security scan failed: {str(error)}"
        )

    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
@app.post("/api/ai/code-review")
async def ai_code_review(request: AIReviewRequest):

    if not request.code.strip():
        raise HTTPException(
            status_code=400,
            detail="Code cannot be empty"
        )

    if len(request.code) > 20000:
        raise HTTPException(
            status_code=400,
            detail="Code exceeds the maximum limit of 20,000 characters"
        )

    prompt = f"""
You are an experienced senior software engineer.

Review the following source code.

Filename: {request.filename}

Code:
{request.code}

Analyze:
1. Bugs and logical errors
2. Code quality and readability
3. Performance issues
4. Potential security vulnerabilities
5. Suggestions for improvement

Explain each issue clearly.

Important rules:
1. Understand the intended purpose of the code before suggesting changes.
22. Preserve existing function and variable names when they are meaningful.
   Do not suggest renaming a function simply because another name is possible.
   Only recommend renaming when the existing name is misleading or incorrect.
3. Avoid unnecessary code changes. Focus on meaningful improvements.
3. Do not give contradictory suggestions.
4. Distinguish actual bugs from optional improvements.
5. Do not invent problems.
6. If the code is correct, clearly state that no issues were found.

Provide a structured review with:
- Bugs
- Code Quality
- Performance
- Security
- Suggested Fixes
"""

    review = await generate_ai_response(prompt)

    return {
        "filename": request.filename,
        "review": review
    }
# ==========================================
# 15. TEMPORARY LOCAL SEMGREP TEST
# ==========================================

if __name__ == "__main__":
    print("Starting Semgrep scan...")

    try:
        scan_data = test_semgrep()
        findings = format_semgrep_findings(scan_data)

        print("\n========== SEMGREP RESULTS ==========")
        print("Semgrep version:", scan_data.get("version"))
        print(
            "Files scanned:",
            len(scan_data.get("paths", {}).get("scanned", [])),
        )
        print("Total scan errors:", len(scan_data.get("errors", [])))
        print("Total security findings:", len(findings))

        for finding in findings:
            print("\n----------------------------")
            print("Rule:", finding["rule_id"])
            print("File:", finding["filename"])
            print("Line:", finding["line"])
            print("Severity:", finding["severity"])
            print("Message:", finding["message"])

        print("\nSemgrep scan completed!")

    except RuntimeError as error:
        print(f"\nSemgrep error: {error}")
