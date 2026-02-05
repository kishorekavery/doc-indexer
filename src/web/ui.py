import shutil
import sys
import asyncio
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse
from scripts.load_docs import load_single_doc

# -------------------------------------------
# FASTAPI APP
# -------------------------------------------
app = FastAPI()

UPLOAD_DIR = Path("pdf_manual")
UPLOAD_DIR.mkdir(exist_ok=True, parents=True)

processing_progress = {}

def update_progress(filename: str, progress: int, message: str):
    processing_progress[filename] = {"progress": progress, "message": message}

# -------------------------------------------
# UI ENDPOINT
# -------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def ui_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8"/>
    <title>Maintwiz Document Indexing – Power UI</title>

    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');

        body {
            font-family: "Inter", sans-serif;
            margin: 0;
            padding: 0;
            height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            background: radial-gradient(circle at top, #1f1f1f, #0d0d0d 70%);
            overflow: hidden;
            color: #fff;
        }

        /* Floating AI glow orb */
        .ai-orb {
            position: absolute;
            width: 300px;
            height: 300px;
            background: radial-gradient(circle, rgba(0,255,200,0.5), rgba(0,0,0,0));
            filter: blur(90px);
            animation: float 6s infinite ease-in-out alternate;
            top: 10%;
            left: 60%;
        }

        @keyframes float {
            0% { transform: translateY(-20px); opacity: 0.5; }
            100% { transform: translateY(20px); opacity: 1; }
        }

        /* Card container */
        .card {
            width: 520px;
            padding: 40px;
            background: rgba(255, 255, 255, 0.07);
            border-radius: 22px;
            border: 1px solid rgba(255,255,255,0.18);
            backdrop-filter: blur(18px);
            box-shadow: 0 0 50px rgba(0,255,200,0.07);
            animation: cardFade 0.8s ease-out;
            position: relative;
            z-index: 10;
        }

        @keyframes cardFade {
            from { opacity: 0; transform: translateY(18px); }
            to   { opacity: 1; transform: translateY(0px); }
        }

        h2 {
            text-align: center;
            font-size: 28px;
            font-weight: 600;
            margin-bottom: 25px;
            background: linear-gradient(90deg, #00f2ff, #00ffa6);
            -webkit-background-clip: text;
            color: transparent;
        }

        /* Upload zone */
        .drop-zone {
            border: 2px dashed rgba(0,255,200,0.4);
            border-radius: 16px;
            padding: 35px;
            text-align: center;
            cursor: pointer;
            transition: 0.35s;
            background: rgba(255,255,255,0.05);
        }

        .drop-zone:hover {
            background: rgba(0,255,200,0.07);
            box-shadow: 0 0 20px rgba(0,255,200,0.2);
        }

        .drop-zone.dragover {
            background: rgba(0,255,200,0.18);
            border-color: #00ffc4;
            box-shadow: 0 0 25px rgba(0,255,200,0.45);
        }

        input[type=file] { display: none; }

        /* Button */
        .upload-btn {
            margin-top: 22px;
            padding: 14px;
            width: 100%;
            border: none;
            border-radius: 12px;
            background: linear-gradient(90deg, #00ffc4, #0091ff);
            color: #000;
            font-size: 17px;
            font-weight: 700;
            cursor: pointer;
            transition: 0.25s ease;
        }

        .upload-btn:hover {
            transform: scale(1.03);
            box-shadow: 0 0 18px rgba(0,255,200,0.38);
        }

        /* Progress bar */
        .progress-bg {
            margin-top: 30px;
            width: 100%;
            height: 30px;
            background: rgba(255,255,255,0.1);
            border-radius: 14px;
            overflow: hidden;
            border: 1px solid rgba(255,255,255,0.15);
        }

        .progress-bar {
            height: 100%;
            width: 0%;
            background: linear-gradient(90deg, #00ffc4, #30ff8f);
            border-radius: 14px;
            text-align: center;
            font-size: 16px;
            font-weight: 700;
            color: black;
            line-height: 30px;
            transition: width 0.35s ease-in-out;
        }

        /* Status log text */
        .status-log {
            margin-top: 18px;
            min-height: 22px;
            font-size: 15px;
            opacity: 0.9;
        }
    </style>
</head>

<body>

<!-- Floating AI Glow -->
<div class="ai-orb"></div>

<div class="card">
    <h2>⚡ Maintwiz AI Document Indexing</h2>

    <div id="dropZone" class="drop-zone">
        <p id="dropText">Drop your PDF here<br><small>(or click to browse)</small></p>
        <input type="file" id="fileInput"/>
    </div>

    <button class="upload-btn" onclick="uploadFile()">Start Processing</button>

    <div class="progress-bg">
        <div id="progressBar" class="progress-bar">0%</div>
    </div>

    <div id="statusText" class="status-log">Waiting for document...</div>
</div>

<script>
    let selectedFile = null;
    let currentFilename = null;
    let progressInterval = null;

    const dropZone = document.getElementById("dropZone");
    const fileInput = document.getElementById("fileInput");

    // click → open file picker
    dropZone.addEventListener("click", () => fileInput.click());

    fileInput.addEventListener("change", () => {
        selectedFile = fileInput.files[0];
        document.getElementById("dropText").innerText = "Selected: " + selectedFile.name;
    });

    dropZone.addEventListener("dragover", e => {
        e.preventDefault();
        dropZone.classList.add("dragover");
    });

    dropZone.addEventListener("dragleave", () => {
        dropZone.classList.remove("dragover");
    });

    dropZone.addEventListener("drop", e => {
        e.preventDefault();
        dropZone.classList.remove("dragover");
        selectedFile = e.dataTransfer.files[0];
        document.getElementById("dropText").innerText = "Selected: " + selectedFile.name;
    });

    // Upload & Process
    function uploadFile() {
        if (!selectedFile) {
            alert("Please pick a file.");
            return;
        }

        let formData = new FormData();
        formData.append("file", selectedFile);

        document.getElementById("statusText").innerText = "Uploading file...";

        fetch("/upload-document/", {
            method: "POST",
            body: formData
        })
            .then(res => res.json())
            .then(data => {
                currentFilename = data.filename;
                document.getElementById("statusText").innerText = "Processing...";
                startProgressPolling();
            })
            .catch(err => {
                console.error(err);
                alert("Upload failed");
            });
    }

    // Poll progress
    function startProgressPolling() {
        if (progressInterval) clearInterval(progressInterval);

        progressInterval = setInterval(() => {
            if (!currentFilename) return;

            fetch(`/progress/${currentFilename}`)
                .then(res => res.json())
                .then(data => {
                    const progress = data.progress || 0;
                    const message = data.message || "Processing...";

                    const bar = document.getElementById("progressBar");
                    bar.style.width = progress + "%";
                    bar.innerText = progress + "%";

                    document.getElementById("statusText").innerText = message;

                    if (progress >= 100) {
                        clearInterval(progressInterval);
                        document.getElementById("statusText").innerText = "🚀 Completed Successfully!";
                    }
                });
        }, 1000);
    }
</script>

</body>
</html> 
"""

# -------------------------------------------
# UPLOAD ENDPOINT
# -------------------------------------------
@app.post("/upload-document/")
async def upload_document(file: UploadFile = File(...)):
    file_path = UPLOAD_DIR / file.filename
    
    # Save file locally
    with file_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Initial progress
    update_progress(file.filename, 0, "Uploaded. Starting processing...")

    # Run async processing in background
    asyncio.create_task(
        load_single_doc(
            filename=file.filename,
            local_path=str(file_path),
            db_name="apollo",
            progress_callback=update_progress
        )
    )

    return {"filename": file.filename, "message": "Processing started."}

# -------------------------------------------
# PROGRESS ENDPOINT
# -------------------------------------------
@app.get("/progress/{filename}")
async def get_progress(filename: str):
    return processing_progress.get(filename, {"progress": 0, "message": "Not started"})
