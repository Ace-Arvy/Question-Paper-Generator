# -*- coding: utf-8 -*-
import os
import sys
import threading
import time
import logging
import subprocess
import urllib.parse
from flask import Flask, render_template, request, send_file, redirect, url_for, flash, jsonify
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import webview
import requests
import shutil
import tempfile
from openpyxl import load_workbook
from io import BytesIO
import argparse

# Configure logging to console only with detailed format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("QuestionGenerator")

# Parse command line arguments
parser = argparse.ArgumentParser()
parser.add_argument('--browser', action='store_true', help='Run in browser mode')
args = parser.parse_args()

def get_base_path():
    """Get the base path for the application with proper handling for frozen apps."""
    if getattr(sys, 'frozen', False):
        # Running in PyInstaller bundle
        base_path = sys._MEIPASS
        logger.debug(f"Running in bundle, MEIPASS: {base_path}")
    else:
        # Running in normal Python environment
        base_path = os.path.dirname(os.path.abspath(__file__))
        logger.debug(f"Running in dev, base path: {base_path}")
    return base_path

BASE_PATH = get_base_path()

def get_app_data_path():
    """Get path to application data directory (for persistent storage)."""
    if sys.platform == 'win32':
        app_data = os.path.join(os.getenv('APPDATA'), 'QuestionPaperGenerator')
    elif sys.platform == 'darwin':
        app_data = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', 'QuestionPaperGenerator')
    else:  # Linux and others
        app_data = os.path.join(os.path.expanduser('~'), '.QuestionPaperGenerator')
    
    os.makedirs(app_data, exist_ok=True)
    logger.debug(f"Application data path: {app_data}")
    return app_data

# Initialize application directories
APP_DATA_PATH = get_app_data_path()
UPLOAD_FOLDER = os.path.join(APP_DATA_PATH, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Load environment variables from either .env file or system variables
def load_environment():
    """Load environment variables with priority to system env vars."""
    # Try to load from .env file in the same directory
    env_path = os.path.join(BASE_PATH, '.env')
    if os.path.exists(env_path):
        load_dotenv(env_path)
        logger.debug(f"Loaded environment from {env_path}")
    
    # Ensure required API key is set
    if not os.getenv('GEMINI_API_KEY'):
        logger.error("GEMINI_API_KEY not found in environment variables")
        raise ValueError("GEMINI_API_KEY environment variable is required")

load_environment()

app = Flask(__name__, 
           template_folder=os.path.join(BASE_PATH, 'templates'),
           static_folder=os.path.join(BASE_PATH, 'static'))
app.secret_key = os.getenv("FLASK_SECRET_KEY", "supersecretkey")

# Configuration
ALLOWED_EXTENSIONS = {"pdf", "txt", "xlsx", "xls", "doc", "docx", "ppt", "pptx", "jpg", "jpeg", "png", "bmp", "tiff"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["ALLOWED_EXTENSIONS"] = ALLOWED_EXTENSIONS
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024  # 32MB upload limit for images and documents

# Import models after configuration
from qg_model import generate_question_bank
from qp_model import generate_question_paper
from qbp_model import populate_question_bank

def allowed_file(filename):
    """Check if the file has an allowed extension."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]

def get_persistent_upload_path(filename):
    """Get absolute path to uploads directory, creating if needed."""
    safe_filename = secure_filename(filename)
    full_path = os.path.join(UPLOAD_FOLDER, safe_filename)
    logger.debug(f"Resolved upload path: {full_path}")
    return full_path

def get_existing_file_path(filename: str) -> str:
    """Resolve a stored file by checking multiple known upload locations.
    Returns absolute path if found, else empty string.
    """
    # Try raw filename first, then a safe variant
    raw = urllib.parse.unquote(filename)
    safe = secure_filename(raw)
    candidates = [
        os.path.join(UPLOAD_FOLDER, raw),
        os.path.join(UPLOAD_FOLDER, safe),                     # App data uploads
        os.path.join(BASE_PATH, 'uploads', raw),               # Project uploads (models save here)
        os.path.join(BASE_PATH, 'uploads', safe),
        os.path.join(os.getcwd(), 'uploads', raw),             # CWD uploads
        os.path.join(os.getcwd(), 'uploads', safe),
    ]
    for path in candidates:
        try:
            if os.path.exists(path) and os.path.getsize(path) > 0:
                return path
        except Exception:
            continue
    return ""

@app.route("/uploads/<path:filename>")
def serve_upload(filename):
    """Serve uploaded/generated files for preview (Excel/Word/PDF)."""
    try:
        decoded_filename = urllib.parse.unquote(filename)
        file_path = get_existing_file_path(decoded_filename)
        logger.debug(f"Serve uploads resolved path: {file_path}")
        if not file_path:
            logger.error(f"Upload not found: {decoded_filename}")
            return ("File not found", 404)

        # Determine mimetype
        file_ext = os.path.splitext(file_path)[1].lower()
        mimetype_map = {
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.xls': 'application/vnd.ms-excel',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.doc': 'application/msword',
            '.pdf': 'application/pdf',
            '.tex': 'text/plain',
            '.txt': 'text/plain',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg'
        }
        mimetype = mimetype_map.get(file_ext, 'application/octet-stream')
        return send_file(file_path, mimetype=mimetype, as_attachment=False, download_name=os.path.basename(file_path))
    except Exception as e:
        logger.error(f"Error serving upload: {e}")
        return ("Error", 500)

def is_valid_excel_file(file_path):
    """Check if the file is a valid Excel file."""
    try:
        wb = load_workbook(file_path)
        wb.close()
        return True
    except Exception as e:
        logger.error(f"Invalid Excel file: {e}")
        return False

def open_file_with_default_app(file_path):
    """Open a file with the default application, handling errors gracefully."""
    try:
        if not os.path.exists(file_path):
            logger.error(f"File not found: {file_path}")
            return False
            
        # Verify Excel file integrity
        if file_path.lower().endswith('.xlsx') and not is_valid_excel_file(file_path):
            logger.error("Invalid Excel file detected")
            return False

        if sys.platform == 'win32':
            os.startfile(file_path)
        elif sys.platform == 'darwin':
            subprocess.run(['open', file_path], check=True)
        else:
            subprocess.run(['xdg-open', file_path], check=True)
        return True
    except Exception as e:
        logger.error(f"Failed to open file: {e}")
        return False

@app.route("/")
def index():
    """Render the home page."""
    logger.info("Accessed home page")
    return render_template("index.html")

@app.route("/chat")
def chat():
    """Render the AI chat interface."""
    logger.info("Accessed chat page")
    return render_template("chat.html")

@app.route("/api/chat", methods=["POST"])
def api_chat():
    """Handle chat API requests with conversational memory."""
    try:
        data = request.get_json()
        message = data.get("message", "").strip()
        conversation_history = data.get("conversation_history", [])
        
        if not message:
            return jsonify({"error": "Message is required"}), 400
        
        # Import Gemini API functionality
        import google.generativeai as genai
        
        # Configure Gemini API
        GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        
        # Use appropriate API key based on model
        if "2.5" in GEMINI_MODEL:
            api_key = os.getenv('GEMINI_API_KEY_PRO') or os.getenv('GEMINI_API_KEY')
        else:
            api_key = os.getenv('GEMINI_API_KEY')
            
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(GEMINI_MODEL)
        
        # Build conversation context
        conversation_context = ""
        if conversation_history:
            conversation_context = "Previous conversation:\n"
            for entry in conversation_history[-10:]:  # Keep last 10 exchanges
                role = entry.get("role", "")
                content = entry.get("content", "")
                if role and content:
                    conversation_context += f"{role}: {content}\n"
            conversation_context += "\nCurrent message:\n"
        
        # Check for AUS/AGA exam paper requests
        if any(keyword in message.lower() for keyword in ["aus exam paper", "aga exam paper", "aus paper", "aga paper"]):
            return handle_exam_paper_request(message, conversation_history)
        
        # Prepare full prompt with context
        full_prompt = conversation_context + message
        
        # Generate response
        response = model.generate_content(full_prompt)
        
        return jsonify({
            "response": response.text,
            "status": "success"
        })
        
    except Exception as e:
        logger.error(f"Error in chat API: {str(e)}")
        return jsonify({
            "error": "Failed to generate response",
            "status": "error"
        }), 500

def handle_exam_paper_request(message, conversation_history):
    """Handle AUS/AGA exam paper generation requests."""
    try:
        import google.generativeai as genai
        
        # Configure Gemini API
        GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        
        if "2.5" in GEMINI_MODEL:
            api_key = os.getenv('GEMINI_API_KEY_PRO') or os.getenv('GEMINI_API_KEY')
        else:
            api_key = os.getenv('GEMINI_API_KEY')
            
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(GEMINI_MODEL)
        
        # Determine paper type
        paper_type = "AUS" if "aus" in message.lower() else "AGA"
        
        # Get appropriate template
        if paper_type == "AUS":
            template = get_aus_template()
        else:
            template = get_aga_template()
        
        # Build context from conversation
        context = ""
        if conversation_history:
            context = "Context from conversation:\n"
            for entry in conversation_history[-5:]:
                content = entry.get("content", "")
                if content:
                    context += f"- {content}\n"
        
        # Create prompt for exam paper generation
        prompt = f"""
You are an expert exam paper creator. Generate a {paper_type} exam paper based on the following:

{context}

Current request: {message}

Please create the exam paper content following the {paper_type} structure. 
- For AUS papers: Include Section A (MCQs) and Section B (10-mark questions with subparts)
- For AGA papers: Include appropriate question types with marks distribution
- Use proper LaTeX formatting
- Include relevant academic content based on the context provided

Return ONLY the LaTeX content that goes between \\begin{{questions}} and \\end{{questions}}, without the document structure.
"""
        
        response = model.generate_content(prompt)
        
        # Combine template with generated content
        if paper_type == "AUS":
            full_paper = template.replace("% QUESTIONS_PLACEHOLDER", response.text)
        else:
            full_paper = template.replace("% QUESTIONS_PLACEHOLDER", response.text)
        
        return jsonify({
            "response": f"Here's your {paper_type} exam paper in LaTeX format:\n\n```latex\n{full_paper}\n```",
            "status": "success",
            "paper_type": paper_type,
            "latex_content": full_paper
        })
        
    except Exception as e:
        logger.error(f"Error generating exam paper: {str(e)}")
        return jsonify({
            "error": f"Failed to generate {paper_type} exam paper",
            "status": "error"
        }), 500

def get_aus_template():
    """Return PDFLaTeX compatible AUS exam paper template."""
    return r"""
\documentclass[12pt, a4paper]{exam}
% Essential packages for PDFLaTeX compatibility
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{textcomp}
\usepackage{gensymb}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{amsfonts}
\usepackage{amsthm}
\usepackage{mathrsfs}
\usepackage{geometry}
\usepackage{graphicx}
\usepackage{tikz}
\usepackage{pgfplots}
\pgfplotsset{compat=1.15}
\usepackage{enumitem}
\usepackage{tabularx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{float}
\usepackage{wrapfig}
\usepackage{multicol}
\usepackage{multirow}
\usepackage{longtable}
\usepackage{xcolor}
\usepackage{setspace}
\usepackage{titlesec}
\usepackage{lastpage}
\usepackage{fancyhdr}
\usepackage{caption}
\usepackage{subcaption}
\usepackage{tcolorbox}
\usepackage[version=4]{mhchem}
\usepackage{chemformula}
\usepackage{siunitx}
\usepackage{hyperref}
\usetikzlibrary{shadows,patterns,shapes.geometric,calc,positioning,arrows.meta}

% PAGE GEOMETRY & SPACING
\geometry{a4paper, margin=1.5cm, top=2cm, bottom=2cm, headheight=15pt}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0.5em}
\renewcommand{\baselinestretch}{1.1}

% CUSTOM COLORS
\definecolor{ashokablue}{RGB}{0, 82, 155}
\definecolor{ashokagold}{RGB}{255, 204, 0}
\definecolor{lightblue}{RGB}{240, 248, 255}

% HEADER & FOOTER
\pagestyle{headandfoot}
\firstpageheader{} {} {\textbf{Document No. ACA/R/08 Rev. 00 Date : 02.02.2022}}
\runningheader{} {} {}
\firstpagefooter{2025-26/Assessment I/Grade VII/Subject} {} {\textbf{Page \thepage\ of \pageref{LastPage}}}
\runningfooter{2025-26/Assessment I/Grade VII/Subject} {} {\textbf{Page \thepage\ of \pageref{LastPage}}}

% Section formatting
\titleformat{\section}{\normalfont\Large\bfseries}{\thesection}{1em}{}
\titlespacing{\section}{0pt}{12pt}{6pt}

% Question formatting
\renewcommand{\questionshook}{\setlength{\itemsep}{12pt}}
\renewcommand{\partshook}{\setlength{\itemsep}{8pt}}

\begin{document}

% LOGO & HEADER
\begin{center}
\includegraphics[width=3cm]{ashoka.png}\\
{\textbf{\textcolor{ashokablue}{ASHOKA GROUP OF SCHOOLS}}}\\
\vspace{0.2cm}
{\textbf{ACADEMIC SESSION 2025–2026}}\\
\vspace{0.3cm}
{\textbf{ASSESSMENT 1}}\\
\vspace{0.3cm}
{\textbf{GRADE VII}}\\
\vspace{0.3cm}
{\textbf{Maximum Marks: 80 \hfill SUBJECT \hfill \hspace{1cm} Time: 2 Hours }}\\
\vspace{0.5cm}

% Instructions box
\tikzstyle{mybox} = [draw=ashokablue, fill=lightblue, very thick, rectangle, rounded corners, inner sep=10pt, inner ysep=10pt]
\begin{tikzpicture}
\node [mybox] {
\begin{minipage}{0.95\textwidth}
\begin{center}
\textbf{\color{ashokablue}INSTRUCTIONS}
\end{center}
\begin{itemize}[leftmargin=*]
\item Answer to this paper must be written on the paper provided separately.
\item You will not be allowed to write during the first 15 minutes. This time is to be spent in reading the question paper.
\item The time given at the head of this paper is the time allowed for writing the answers.
\item Attempt all questions from \textbf{Section I} and any \textbf{four} questions from \textbf{Section II}.
\item The intended marks for questions or parts of questions are given in brackets [ ].
\item All working, including rough work, should be done on the same sheet as the rest of the answer.
\item Draw neat diagrams wherever necessary.
\end{itemize}
\end{minipage}
};
\end{tikzpicture}
\end{center}

\begin{center}
\textbf{\color{black} SECTION I (40 Marks) \\ (Attempt all questions)}
\end{center}

\begin{questions}
% QUESTIONS_PLACEHOLDER
\end{questions}

\begin{center}
\textbf{\Large }
\end{center}

\end{document}
"""

def get_aga_template():
    """Return PDFLaTeX compatible AGA exam paper template."""
    return r"""
\documentclass[11pt]{exam}
% Essential packages for PDFLaTeX compatibility
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{textcomp}
\usepackage{gensymb}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{amsfonts}
\usepackage{amsthm}
\usepackage{mathrsfs}
\usepackage{geometry}
\usepackage{graphicx}
\usepackage{tikz}
\usepackage{pgfplots}
\pgfplotsset{compat=1.15}
\usepackage{enumitem}
\usepackage{lastpage}
\usepackage{fancyhdr}
\usepackage{booktabs}
\usepackage{array}
\usepackage{tabularx}
\usepackage{multirow}
\usepackage{multicol}
\usepackage{longtable}
\usepackage{float}
\usepackage{wrapfig}
\usepackage{caption}
\usepackage{subcaption}
\usepackage{xcolor}
\usepackage{setspace}
\usepackage{tcolorbox}
\usepackage[version=4]{mhchem}
\usepackage{chemformula}
\usepackage{siunitx}
\usepackage{hyperref}
\usetikzlibrary{shapes, shadows, arrows.meta, positioning, patterns, angles, quotes, calc}

\geometry{a4paper, margin=1in}

% HEADER & FOOTER
\pagestyle{fancy}
\fancyhf{} % Clear all header and footer fields
\fancyhead[R]{\textsc{AGA Term1//2025-2026/Grade-7/Subject/Paper1}}
\fancyfoot[C]{Page \thepage\ of \pageref{LastPage}}
\fancyfoot[R]{\textsc{Page Total - }}
\renewcommand{\headrulewidth}{1pt}
\renewcommand{\footrulewidth}{1pt}

\pointpoints{mark}{marks}
\boxedpoints
\pointsdroppedatright
\marginpointname{ \points}

\begin{document}

\begin{questions}
% QUESTIONS_PLACEHOLDER
\end{questions}

\newpage
\begin{center}
\textbf{BLANK PAGE}
\end{center}

\end{document}
"""

def extract_file_content(file_path, filename):
    """Extract content from various file types including OCR for images."""
    file_ext = filename.lower().split('.')[-1]
    content = ""
    
    try:
        if file_ext == 'txt':
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
        elif file_ext == 'pdf':
            try:
                import PyMuPDF as fitz
                doc = fitz.open(file_path)
                content = ""
                for page in doc:
                    content += page.get_text()
                doc.close()
            except Exception as e:
                logger.warning(f"PDF extraction failed: {e}")
                content = f"PDF file uploaded: {filename} (content extraction failed)"
                
        elif file_ext in ['doc', 'docx']:
            try:
                from docx import Document
                doc = Document(file_path)
                content = "\n".join([paragraph.text for paragraph in doc.paragraphs])
            except Exception as e:
                logger.warning(f"Word document extraction failed: {e}")
                content = f"Word document uploaded: {filename} (content extraction failed)"
                
        elif file_ext in ['xls', 'xlsx']:
            try:
                import pandas as pd
                df = pd.read_excel(file_path)
                content = df.to_string()
            except Exception as e:
                logger.warning(f"Excel extraction failed: {e}")
                content = f"Excel file uploaded: {filename} (content extraction failed)"
                
        elif file_ext in ['ppt', 'pptx']:
            try:
                from pptx import Presentation
                prs = Presentation(file_path)
                content = ""
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text"):
                            content += shape.text + "\n"
            except Exception as e:
                logger.warning(f"PowerPoint extraction failed: {e}")
                content = f"PowerPoint file uploaded: {filename} (content extraction failed)"
                
        elif file_ext in ['jpg', 'jpeg', 'png', 'bmp', 'tiff']:
            try:
                import pytesseract
                from PIL import Image
                
                # Open and process image
                image = Image.open(file_path)
                
                # Convert to RGB if necessary
                if image.mode != 'RGB':
                    image = image.convert('RGB')
                
                # Extract text using OCR
                extracted_text = pytesseract.image_to_string(image)
                content = f"Image OCR Content:\n{extracted_text}"
                
                if not extracted_text.strip():
                    content = f"Image uploaded: {filename} (no text detected)"
                    
            except Exception as e:
                logger.warning(f"Image OCR failed: {e}")
                content = f"Image uploaded: {filename} (OCR processing failed)"
        
        else:
            content = f"File uploaded: {filename} (unsupported format for content extraction)"
            
    except Exception as e:
        logger.error(f"File content extraction error: {e}")
        content = f"File uploaded: {filename} (content extraction error)"
    
    return content

@app.route("/api/chat/upload", methods=["POST"])
def api_chat_upload():
    """Handle file uploads for chat with comprehensive file type support."""
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({"error": "No file selected"}), 400
        
        if not allowed_file(file.filename):
            supported_types = ", ".join(sorted(ALLOWED_EXTENSIONS))
            return jsonify({
                "error": f"File type not supported. Supported types: {supported_types}"
            }), 400
        
        # Save file
        filename = secure_filename(file.filename)
        file_path = get_persistent_upload_path(filename)
        file.save(file_path)
        
        # Extract content based on file type
        file_content = extract_file_content(file_path, filename)
        
        # Truncate content if too long for preview
        preview_content = file_content
        if len(file_content) > 1500:
            preview_content = file_content[:1500] + f"... (truncated, total length: {len(file_content)} characters)"
        
        return jsonify({
            "filename": filename,
            "content": preview_content,
            "full_content": file_content,
            "file_type": filename.lower().split('.')[-1],
            "status": "success"
        })
        
    except Exception as e:
        logger.error(f"Error in chat upload: {str(e)}")
        return jsonify({
            "error": "Failed to upload file",
            "status": "error"
        }), 500

@app.route("/generate_questions", methods=["GET", "POST"])
def generate_questions():
    """Handle question bank generation requests."""
    try:
        if request.method == "POST":
            logger.info("Starting question bank generation")
            
            # Input validation
            grade = request.form.get("grade", "").strip()
            subject = request.form.get("subject", "").strip()
            topic = request.form.get("topic", "").strip()
            
            if not all([grade, subject, topic]):
                flash("Please fill all required fields", "danger")
                return redirect(url_for("generate_questions"))
                
            question_types = request.form.getlist("question_types[]")
            if not question_types:
                flash("Please select at least one question type", "danger")
                return redirect(url_for("generate_questions"))

            # Process marks and counts
            marks_map = {}
            count_map = {}
            for qtype in question_types:
                try:
                    marks_val = request.form.get(f"marks_for_type[{qtype}]", "1")
                    count_val = request.form.get(f"count_for_type[{qtype}]", "1")
                    marks_map[qtype] = int(marks_val)
                    count_map[qtype] = int(count_val)
                except ValueError:
                    flash("Invalid marks or count values", "danger")
                    return redirect(url_for("generate_questions"))

            blooms_levels = request.form.getlist("blooms_levels")
            custom_prompt = request.form.get("custom_prompt", "").strip()
            syllabus = request.files.get("syllabus")
            include_images = request.form.get("include_images") == "on"
            
            # Calculate total number of questions
            num_questions = sum(count_map.values())
            
            # Handle syllabus file upload
            syllabus_path = None
            if syllabus and syllabus.filename:
                if allowed_file(syllabus.filename):
                    filename = secure_filename(syllabus.filename)
                    syllabus_path = get_persistent_upload_path(filename)
                    try:
                        syllabus.save(syllabus_path)
                        logger.info(f"Syllabus saved: {syllabus_path}")
                    except Exception as e:
                        logger.error(f"Error saving syllabus: {e}")
                        flash("Error saving syllabus file", "danger")
                        syllabus_path = None
                else:
                    flash("Invalid syllabus file format. Only PDF and TXT files are supported.", "danger")
                    return redirect(url_for("generate_questions"))

            # Get export format
            export_format = request.form.get("export_format", "excel")
            
            # Enhance custom prompt for numerical questions
            if "Numerical" in question_types:
                numerical_enhancement = f"""
                For Numerical/Calculation questions in {subject}:
                - Include step-by-step calculations
                - Provide proper units and measurements
                - Focus on computational problems requiring numerical answers
                - Include formula-based questions where applicable
                """
                custom_prompt = f"{custom_prompt}\n{numerical_enhancement}" if custom_prompt else numerical_enhancement

            # Generate question bank
            try:
                file_path = generate_question_bank(
                    grade=grade,
                    subject=subject,
                    topic=topic,
                    question_types=question_types,
                    marks_map=marks_map,
                    count_map=count_map,
                    num_questions=num_questions,
                    board=request.form.get("board", "").strip(),
                    blooms_levels=blooms_levels,
                    syllabus_path=syllabus_path,
                    custom_prompt=custom_prompt,
                    include_images=include_images,
                    export_format=export_format
                )
                
                if not os.path.isfile(file_path):
                    flash("Failed to generate question bank", "danger")
                    return redirect(url_for("generate_questions"))

                flash("Question Bank generated successfully!", "success")
                filename = os.path.basename(file_path)
                file_type = "word" if export_format == "word" else "excel"
                return render_template(
                    "preview.html",
                    filename=filename,
                    file_type=file_type,
                    download_url=url_for("download", filename=filename)
                )
            
            except Exception as e:
                logger.error(f"Error in question generation: {str(e)}")
                flash(f"An error occurred during generation: {str(e)}", "danger")
                return redirect(url_for("generate_questions"))

        return render_template("question_generation.html")
    
    except Exception as e:
        logger.error(f"Unexpected error in generate_questions: {str(e)}")
        flash("An unexpected error occurred. Please try again.", "danger")
        return redirect(url_for("generate_questions"))

@app.route("/generate_paper", methods=["GET", "POST"])
def generate_qp():
    """Handle question paper generation requests."""
    try:
        if request.method == "POST":
            logger.info("Starting question paper generation")
            
            # Input validation
            grade = request.form.get("grade", "").strip()
            subject = request.form.get("subject", "").strip()
            
            try:
                total_marks = int(request.form.get("total_marks", 0))
                num_questions = int(request.form.get("num_questions", 0))
                easy_questions = int(request.form.get("easy_questions", 0))
                medium_questions = int(request.form.get("medium_questions", 0))
                hard_questions = int(request.form.get("hard_questions", 0))
                
                if total_marks <= 0 or num_questions <= 0:
                    raise ValueError("Marks and questions must be positive")
                    
            except (ValueError, TypeError):
                flash("Invalid marks or question values", "danger")
                return redirect(url_for("generate_qp"))

            difficulty_split = {
                "easy": easy_questions,
                "medium": medium_questions,
                "hard": hard_questions
            }
            
            board = request.form.get("board", "").strip()
            blooms_levels = request.form.getlist("blooms_levels")
            custom_instructions = request.form.get("custom_instructions", "").strip()
            
            # Handle file uploads
            syllabus_path = sample_path = question_bank_path = blueprint_path = None
            use_question_bank_only = request.form.get("use_question_bank_only") == "on"
            
            syllabus = request.files.get("syllabus")
            if syllabus and syllabus.filename:
                if allowed_file(syllabus.filename):
                    filename = secure_filename(syllabus.filename)
                    syllabus_path = get_persistent_upload_path(filename)
                    try:
                        syllabus.save(syllabus_path)
                        logger.info(f"Syllabus saved: {syllabus_path}")
                    except Exception as e:
                        logger.error(f"Error saving syllabus: {e}")
                        syllabus_path = None
                else:
                    flash("Invalid syllabus file format", "danger")
                    return redirect(url_for("generate_qp"))
            
            sample_paper = request.files.get("sample_paper")
            if sample_paper and sample_paper.filename:
                if allowed_file(sample_paper.filename):
                    filename = secure_filename(sample_paper.filename)
                    sample_path = get_persistent_upload_path(filename)
                    try:
                        sample_paper.save(sample_path)
                        logger.info(f"Sample paper saved: {sample_path}")
                    except Exception as e:
                        logger.error(f"Error saving sample paper: {e}")
                        sample_path = None
                else:
                    flash("Invalid sample paper format", "danger")
                    return redirect(url_for("generate_qp"))

            # Handle question bank file
            question_bank = request.files.get("question_bank")
            if question_bank and question_bank.filename:
                if allowed_file(question_bank.filename):
                    filename = secure_filename(question_bank.filename)
                    question_bank_path = get_persistent_upload_path(filename)
                    try:
                        question_bank.save(question_bank_path)
                        logger.info(f"Question bank saved: {question_bank_path}")
                    except Exception as e:
                        logger.error(f"Error saving question bank: {e}")
                        question_bank_path = None
                else:
                    flash("Invalid question bank file format", "danger")
                    return redirect(url_for("generate_qp"))

            # Handle blueprint file
            paper_blueprint = request.files.get("paper_blueprint")
            if paper_blueprint and paper_blueprint.filename:
                if allowed_file(paper_blueprint.filename):
                    filename = secure_filename(paper_blueprint.filename)
                    blueprint_path = get_persistent_upload_path(filename)
                    try:
                        paper_blueprint.save(blueprint_path)
                        logger.info(f"Paper blueprint saved: {blueprint_path}")
                    except Exception as e:
                        logger.error(f"Error saving blueprint: {e}")
                        blueprint_path = None
                else:
                    flash("Invalid blueprint file format", "danger")
                    return redirect(url_for("generate_qp"))

            # Validation for question bank mode
            if use_question_bank_only and not question_bank_path:
                flash("Question bank file is required when using question bank mode", "danger")
                return redirect(url_for("generate_qp"))

            # Get image generation preference
            include_images = request.form.get("include_images") == "on"
            logger.info(f"[IMAGE] Image generation setting: {'enabled' if include_images else 'disabled'}")
            
            # Get paper template preference
            paper_template = request.form.get("paper_template", "default").strip()
            logger.info(f"Using paper template: {paper_template}")
            
            # Generate question paper
            try:
                pdf_path, tex_path, preview_html, error = generate_question_paper(
                    grade=grade,
                    subject=subject,
                    total_marks=total_marks,
                    difficulty_split=difficulty_split,
                    num_questions=num_questions,
                    board=board,
                    blooms_levels=blooms_levels,
                    custom_instructions=custom_instructions,
                    syllabus_path=syllabus_path,
                    sample_path=sample_path,
                    include_images=include_images,
                    paper_template=paper_template,
                    question_bank_path=question_bank_path,
                    use_question_bank_only=use_question_bank_only,
                    blueprint_path=blueprint_path
                )
                if error:
                    flash(error, "danger")
                    return redirect(url_for("generate_qp"))

                return render_template(
                    "preview.html",
                    preview_html=preview_html,
                    pdf_filename=os.path.basename(pdf_path),
                    tex_filename=os.path.basename(tex_path),
                    filename=os.path.basename(pdf_path),
                    file_type="pdf",
                    preview_type="pdf"
                )
            except Exception as e:
                logger.error(f"Error in paper generation: {str(e)}")
                flash(f"An error occurred during generation: {str(e)}", "danger")
                return redirect(url_for("generate_qp"))

        return render_template("question_paper.html")
    
    except Exception as e:
        logger.error(f"Unexpected error in generate_qp: {str(e)}")
        flash("An unexpected error occurred. Please try again.", "danger")
        return redirect(url_for("generate_qp"))

@app.route("/upload_question_bank", methods=["GET", "POST"])
def upload_question_bank():
    """Handle question bank population requests."""
    try:
        if request.method == "POST":
            logger.info("Starting question bank population")
            
            # Input validation
            grade = request.form.get("grade", "").strip()
            subject = request.form.get("subject", "").strip()
            board = request.form.get("board", "").strip()
            
            if not all([grade, subject, board]):
                flash("Please fill all required fields", "danger")
                return redirect(url_for("upload_question_bank"))

            try:
                num_questions = int(request.form.get("num_questions", 0))
                if num_questions <= 0:
                    raise ValueError("Number of questions must be positive")
            except (ValueError, TypeError):
                flash("Invalid number of questions", "danger")
                return redirect(url_for("upload_question_bank"))

            blooms_levels = request.form.getlist("blooms_levels")
            custom_prompt = request.form.get("custom_prompt", "").strip()
            question_bank = request.files.get("question_bank")

            if not question_bank or not question_bank.filename:
                flash("No question bank file selected", "danger")
                return redirect(url_for("upload_question_bank"))

            if not allowed_file(question_bank.filename):
                flash("Invalid file format. Only Excel files are supported.", "danger")
                return redirect(url_for("upload_question_bank"))

            # Save uploaded file
            filename = secure_filename(question_bank.filename)
            question_bank_path = get_persistent_upload_path(filename)
            try:
                question_bank.save(question_bank_path)
                logger.info(f"Question bank saved: {question_bank_path}")
            except Exception as e:
                logger.error(f"Error saving question bank: {e}")
                flash("Error saving question bank file", "danger")
                return redirect(url_for("upload_question_bank"))

            # Populate question bank
            try:
                populated_excel_path = populate_question_bank(
                    grade=grade,
                    subject=subject,
                    board=board,
                    blooms_levels=blooms_levels,
                    question_bank_path=question_bank_path,
                    num_questions=num_questions,
                    custom_prompt=custom_prompt
                )
                
                return send_file(
                    populated_excel_path,
                    as_attachment=True,
                    download_name=f"Populated_{filename}"
                )
            
            except KeyError as e:
                flash(f"Invalid Excel format: {str(e)}", "danger")
                return redirect(url_for("upload_question_bank"))
            except Exception as e:
                logger.error(f"Error in question bank population: {str(e)}")
                flash(f"An error occurred during population: {str(e)}", "danger")
                return redirect(url_for("upload_question_bank"))

        return render_template("upload_question_bank.html")
    
    except Exception as e:
        logger.error(f"Unexpected error in upload_question_bank: {str(e)}")
        flash("An unexpected error occurred. Please try again.", "danger")
        return redirect(url_for("upload_question_bank"))

@app.route("/download/<path:filename>")
def download(filename):
    """Handle file download with proper file handling and corruption prevention."""
    try:
        # Decode URL-encoded filename
        decoded_filename = urllib.parse.unquote(filename)
        logger.debug(f"Download requested for: {decoded_filename}")
        
        # Get the absolute path to the file (supports multiple upload roots)
        file_path = get_existing_file_path(decoded_filename)
        logger.debug(f"Resolved file path: {file_path}")
        
        if not file_path:
            logger.error(f"File not found at path: {file_path}")
            flash("File not found", "danger")
            return redirect(url_for("index"))

        # Verify file integrity before download
        try:
            file_size = os.path.getsize(file_path)
            if file_size == 0:
                logger.error(f"File is empty: {file_path}")
                flash("File is corrupted or empty", "danger")
                return redirect(url_for("index"))
        except Exception as size_error:
            logger.error(f"Cannot read file size: {size_error}")
            flash("File access error", "danger")
            return redirect(url_for("index"))

        # Verify Excel file integrity before sending
        if file_path.lower().endswith('.xlsx'):
            try:
                wb = load_workbook(file_path)
                wb.close()
            except Exception as e:
                logger.error(f"Invalid Excel file detected: {e}")
                flash("The generated Excel file is corrupted. Please try again.", "danger")
                return redirect(url_for("index"))

        # For desktop app mode (webview)
        if 'webview' in request.headers.get('User-Agent', '').lower():
            logger.debug("Detected desktop app mode - attempting to open file directly")
            if open_file_with_default_app(file_path):
                return jsonify({"status": "success", "message": "File opened successfully"})
            else:
                return jsonify({"status": "error", "message": "Failed to open file"}), 500
        
        # For browser mode - determine proper mimetype and handle download
        logger.debug("Browser mode - preparing file download")
        
        # Determine mimetype based on file extension
        file_ext = os.path.splitext(file_path)[1].lower()
        mimetype_map = {
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.xls': 'application/vnd.ms-excel',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.doc': 'application/msword',
            '.pdf': 'application/pdf',
            '.tex': 'text/plain',
            '.txt': 'text/plain'
        }
        
        mimetype = mimetype_map.get(file_ext, 'application/octet-stream')
        
        # Use send_file directly with the file path for better handling
        response = send_file(
            file_path,
            as_attachment=True,
            download_name=os.path.basename(file_path),
            mimetype=mimetype
        )
        
        # Add headers to prevent caching and ensure proper download
        response.headers['Content-Length'] = str(file_size)
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        
        logger.info(f"File download initiated: {decoded_filename} ({file_size} bytes)")
        return response
    
    except Exception as e:
        logger.error(f"Error during download: {str(e)}", exc_info=True)
        flash("An error occurred during download", "danger")
        return redirect(url_for("index"))

@app.route("/open_file/<path:filename>")
def open_file(filename):
    """API endpoint to open files directly."""
    try:
        decoded_filename = urllib.parse.unquote(filename)
        file_path = get_persistent_upload_path(decoded_filename)
        logger.debug(f"Attempting to open file: {file_path}")
        
        if not os.path.exists(file_path):
            logger.error(f"File not found: {file_path}")
            return jsonify({"status": "error", "message": "File not found"}), 404
        
        if os.name == 'nt':
            os.startfile(file_path)
        elif sys.platform == 'darwin':
            subprocess.run(['open', file_path], check=True)
        else:
            subprocess.run(['xdg-open', file_path], check=True)
        
        logger.info("File opened successfully")
        return jsonify({"status": "success", "message": "File opened"})
    except Exception as e:
        logger.error(f"Error opening file: {str(e)}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500
    
class DesktopAPI:
    def __init__(self):
        self.logger = logging.getLogger("DesktopAPI")
        self.window = None

    def set_window(self, window):
        self.window = window

    def show_message(self, title, message):
        """Show a message dialog in the desktop app."""
        try:
            if self.window:
                self.window.create_confirmation_dialog(title, message)
                return True
            return False
        except Exception as e:
            self.logger.error(f"Error showing message: {e}")
            return False

    def open_file(self, file_path):
        """Open a file with the default application."""
        return open_file_with_default_app(file_path)

    def handle_download(self, url):
        """Handle file download and opening in desktop app with proper file handling."""
        try:
            # First download the file
            response = requests.get(f"http://127.0.0.1:5000{url}", stream=True)
            if response.status_code != 200:
                self.logger.error(f"Failed to download file: {response.status_code}")
                return False

            # Extract filename from URL
            filename = urllib.parse.unquote(url.split('/')[-1])
            file_path = os.path.join(UPLOAD_FOLDER, filename)
            
            # Ensure upload directory exists
            os.makedirs(UPLOAD_FOLDER, exist_ok=True)

            # Save the file in binary mode to prevent corruption
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:  # filter out keep-alive new chunks
                        f.write(chunk)
            
            self.logger.info(f"File saved successfully to: {file_path}")
            
            # Verify the file was saved correctly
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                self.logger.error("File was not saved correctly")
                return False
                
            # Verify Excel file integrity
            if file_path.lower().endswith('.xlsx'):
                try:
                    wb = load_workbook(file_path)
                    wb.close()
                except Exception as e:
                    self.logger.error(f"Invalid Excel file detected: {e}")
                    return False
                
            # Open the file
            return self.open_file(file_path)
        except Exception as e:
            self.logger.error(f"Error in handle_download: {e}")
            return False

def create_window():
    """Create and configure the webview window."""
    try:
        # Set up paths - look for icon in both possible locations
        icon_path = None
        possible_icon_locations = [
            os.path.join(BASE_PATH, 'static', 'app_icon.ico'),
            os.path.join(APP_DATA_PATH, 'static', 'app_icon.ico')
        ]
        
        for loc in possible_icon_locations:
            if os.path.exists(loc):
                icon_path = loc
                break
        
        # Create API instance
        api = DesktopAPI()
        
        # Create window
        window = webview.create_window(
            "Question Paper Generator",
            "http://127.0.0.1:5000",
            width=1200,
            height=800,
            min_size=(900, 600),
            confirm_close=True,
            background_color='#f5f7fa'
        )
        
        api.set_window(window)
        
        # Set window icon for Windows
        if sys.platform == 'win32' and icon_path:
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('com.edutech.questionpapergenerator')
                if hasattr(window, 'set_icon'):
                    window.set_icon(icon_path)
            except Exception as e:
                logger.warning(f"Could not set window icon: {e}")
        
        # Expose API methods
        window.expose(
            api.show_message,
            api.handle_download,
            api.open_file
        )
        
        return window
    except Exception as e:
        logger.error(f"Error creating window: {e}", exc_info=True)
        raise

def run_flask():
    """Run the Flask application."""
    try:
        from waitress import serve
        logger.info("Using Waitress server for desktop mode")
        serve(app, host='127.0.0.1', port=5000, threads=4)
    except ImportError:
        logger.warning("Waitress not available, using Flask dev server")
        app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)

if __name__ == "__main__":
    logger.info(f"Application starting with BASE_PATH: {BASE_PATH}")
    logger.info(f"Application data will be stored in: {APP_DATA_PATH}")
    
    if args.browser:
        logger.info("Running in browser mode")
        # Use Waitress for better static file handling even in browser mode
        try:
            from waitress import serve
            logger.info("Using Waitress server for better performance")
            serve(app, host='127.0.0.1', port=5000, threads=4)
        except ImportError:
            logger.warning("Waitress not available, falling back to Flask dev server")
            app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)
    else:
        logger.info("Running in desktop application mode")
        try:
            # Start Flask in a separate thread for desktop mode
            flask_thread = threading.Thread(target=run_flask)
            flask_thread.daemon = True
            flask_thread.start()
            
            # Wait for Flask to start
            time.sleep(2)
            
            window = create_window()
            webview.start(
                debug=False,
                http_server=True,
                gui='edgechromium' if sys.platform == 'win32' else None,
                storage_path=os.path.join(APP_DATA_PATH, 'webview_storage')
            )
        except Exception as e:
            logger.error(f"Failed to start desktop mode: {e}", exc_info=True)
            logger.info("Falling back to browser mode")
            try:
                from waitress import serve
                logger.info("Using Waitress server for fallback")
                serve(app, host='127.0.0.1', port=5000, threads=4)
            except ImportError:
                logger.warning("Waitress not available, using Flask dev server")
                app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)