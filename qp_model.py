# qp_model.py
import os
import subprocess
import fitz  # PyMuPDF
import pytesseract
from PIL import Image
from dotenv import load_dotenv
from datetime import datetime
try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    try:
        import google.generativeai as genai
        GENAI_AVAILABLE = True
        types = None
    except ImportError:
        GENAI_AVAILABLE = False
        genai = None
        types = None
import re
import logging
import traceback
try:
    from pylatexenc.latexencode import unicode_to_latex
    LATEX_ENCODE_AVAILABLE = True
except ImportError:
    LATEX_ENCODE_AVAILABLE = False
    def unicode_to_latex(text):
        """Fallback function when pylatexenc is not available"""
        return text
import hashlib
import time
from typing import Optional, List, Dict, Any
from imagen import generate_diagram_image
import pandas as pd

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("qp_generator.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("QPGenerator")

load_dotenv()
import os
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# API Key Configuration based on model version
API_KEY_2_0_FLASH = os.getenv("GEMINI_API_KEY")      # For 2.0-flash model
API_KEY_2_5_PRO = os.getenv("GEMINI_API_KEY_PRO")    # For 2.5 models (both flash and pro)

# Smart API key selection based on model
if "2.5" in GEMINI_MODEL:
    # Both 2.5-flash and 2.5-pro use the same PRO API key
    API_KEY = API_KEY_2_5_PRO
    print(f"Using PRO API key for {GEMINI_MODEL}")
elif "2.0" in GEMINI_MODEL:
    # 2.0-flash uses the standard API key
    API_KEY = API_KEY_2_0_FLASH
    print(f"Using standard API key for {GEMINI_MODEL}")
else:
    # Fallback to standard API key
    API_KEY = API_KEY_2_0_FLASH
    print(f"Using fallback API key for {GEMINI_MODEL}")

if not API_KEY:
    raise ValueError(f"No API key found for model {GEMINI_MODEL}. Check your .env file.")

if GENAI_AVAILABLE:
    if hasattr(genai, 'Client'):
        client = genai.Client(api_key=API_KEY)
    else:
        genai.configure(api_key=API_KEY)
        client = None
    print(f"[OK] Configured Gemini API for {GEMINI_MODEL}")
else:
    client = None

# Usage: set GEMINI_MODEL in .env to 'gemini-2.0-flash', 'gemini-2.5-pro', or 'gemini-2.5-flash'.
# API Keys:
# - GEMINI_API_KEY: For 2.0-flash model
# - GEMINI_API_KEY_PRO: For 2.5 models (both flash and pro)
#
# Example .env:
# GEMINI_MODEL=gemini-2.5-flash
# GEMINI_API_KEY=your-2.0-flash-key
# GEMINI_API_KEY_PRO=your-2.5-models-key

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Set up Tesseract OCR path
pytesseract.pytesseract.tesseract_cmd = os.getenv(
    "TESSERACT_CMD",
    r"D:\Tesseract\tesseract.exe"
)

# Enhanced LaTeX template configuration - Foolproof version
LATEX_PACKAGES = r"""
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{graphicx}
\usepackage[a4paper, margin=1in]{geometry}
\usepackage{enumitem}
\usepackage{xcolor}
\usepackage{booktabs}
\usepackage{array}
\usepackage{tabularx}
\usepackage{multirow}
\usepackage{float}
\usepackage{longtable}
\usepackage{hyperref}
\usepackage{lmodern}
\usepackage{titlesec}
\usepackage{fancyhdr}
\usepackage{lastpage}
\usepackage{textcomp}
\usepackage{gensymb}
\usepackage{caption}
\usepackage{wrapfig}
\usepackage{setspace}
\usepackage{multicol}
\usepackage{tcolorbox}

% Custom commands for compatibility
\newcommand{\si}[1]{\text{#1}}
\newcommand{\SI}[2]{#1\text{ #2}}
\newcommand{\num}[1]{#1}
\newcommand{\ang}[1]{#1\textdegree}
\newcommand{\degree}{\textdegree}
\newcommand{\celsius}{\textdegree C}
\newcommand{\fahrenheit}{\textdegree F}
\newcommand{\kelvin}{K}
\newcommand{\ohm}{\Omega}
\newcommand{\micro}{\mu}
\newcommand{\per}{/}
\newcommand{\squared}{^2}
\newcommand{\cubed}{^3}
\newcommand{\tothe}{^}
\newcommand{\raiseto}{^}
\newcommand{\raisetothe}{^}
"""

LATEX_HEADER = r"""
\setlength{\parindent}{0pt}
\setlength{\headheight}{15pt}
\addtolength{\topmargin}{-3pt}

% Header and Footer
\pagestyle{fancy}
\fancyhf{}
\rhead{\textsc{Assessment}}
\lhead{\textsc{Academic Session}}
\cfoot{Page \thepage\ of \pageref{LastPage}}
\renewcommand{\headrulewidth}{0.4pt}
\renewcommand{\footrulewidth}{0.4pt}

% Custom symbols
\newcommand{\rupee}{\textdollar}
\newcommand{\degreeC}{\degree C}

% Diagram placeholder
\newcommand{\diagramplaceholder}[1]{%
\begin{center}
\fbox{\parbox{0.8\linewidth}{\centering\textbf{Diagram:} #1\\[2cm]}}
\end{center}
}

% Table placeholder
\newcommand{\tableplaceholder}[1]{%
\begin{center}
\begin{tabular}{|c|c|c|}
\hline
\multicolumn{3}{|c|}{\textbf{Table: #1}} \\
\hline
Column 1 & Column 2 & Column 3 \\
\hline
Data 1 & Data 2 & Data 3 \\
\hline
Data 4 & Data 5 & Data 6 \\
\hline
\end{tabular}
\end{center}
}
"""

def extract_text_from_pdf(path: str) -> str:
    """Robust PDF text extraction with OCR fallback."""
    try:
        logger.info(f"Extracting text from PDF: {path}")
        doc = fitz.open(path)
        text = ""
        for page_num in range(doc.page_count):
            page = doc.load_page(page_num)
            try:
                page_text = page.get_text("text")  # type: ignore
            except Exception as e:
                logger.error(f"Text extraction error: {e}")
                page_text = ""
            if len(page_text.strip()) < 50:
                logger.debug(f"Page {page_num+1}: Using OCR for text extraction")
                try:
                    pix = page.get_pixmap(dpi=200)  # type: ignore
                    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    page_text = pytesseract.image_to_string(img, config='--psm 6')
                except Exception as e:
                    logger.error(f"PixMap/OCR error: {e}")
                    page_text = ""
            text += page_text + "\n"
        logger.info(f"Extracted {len(text)} characters from PDF")
        return text.strip()
    except Exception as e:
        logger.error(f"PDF extraction error: {e}\n{traceback.format_exc()}")
        return f"Error reading PDF: {e}"
    
def latex_escape(text: str) -> str:
    """Convert unicode to LaTeX with proper math mode handling, do not escape $ in math expressions."""
    try:
        logger.debug("Escaping text for LaTeX")
        # Protect math blocks so we don't escape $ inside them
        math_blocks = []
        def protect_math(match):
            math_blocks.append(match.group(0))
            return f"@@MATH{len(math_blocks)-1}@@"

        # Patterns for math environments
        patterns = [
            r'\$\$.*?\$\$', 
            r'\$.*?\$', 
            r'\\\(.*?\\\)', 
            r'\\\[.*?\\\]', 
            r'\\begin\{equation\}.*?\\end\{equation\}',
            r'\\begin\{align\}.*?\\end\{align\}'
        ]
        protected = text
        for pattern in patterns:
            protected = re.sub(pattern, protect_math, protected, flags=re.DOTALL)

        # Escape special characters except $ (since $ is used for math)
        custom_replacements = {
            '&': r'\&', 
            '#': r'\#', 
            '_': r'\_', 
            '^': r'\^{}', 
            '~': r'\textasciitilde{}',
            '%': r'\%',
            'Ω': r'\Omega',
        }
        for char, replacement in custom_replacements.items():
            protected = protected.replace(char, replacement)

        # Restore math blocks
        for i, math_block in enumerate(math_blocks):
            protected = protected.replace(f"@@MATH{i}@@", math_block)
        return protected
    except Exception as e:
        logger.error(f"LaTeX escaping error: {e}")
        return text

def extract_metadata(question: str) -> dict:
    """Extract marks and special requirements from question text."""
    logger.debug("Extracting question metadata")
    marks_match = re.search(r'\[(\d+)\]', question)
    marks = marks_match.group(1) if marks_match else "0"
    
    needs_diagram = "[DIAGRAM REQUIRED]" in question.upper()
    needs_table = "[TABLE REQUIRED]" in question.upper()
    is_mcq = "[MULTIPLE CHOICE]" in question.upper()
    
    blooms_level = None
    blooms_keywords = ["remember", "understand", "apply", "analyze", "evaluate", "create", "synthesize"]
    for keyword in blooms_keywords:
        if f"[{keyword.upper()}]" in question.upper():
            blooms_level = keyword.capitalize()
            break
    
    clean_question = re.sub(r'\s*\[\d+\]\s*', '', question).strip()
    clean_question = re.sub(r'\[DIAGRAM REQUIRED\]', '', clean_question, flags=re.IGNORECASE).strip()
    clean_question = re.sub(r'\[TABLE REQUIRED\]', '', clean_question, flags=re.IGNORECASE).strip()
    clean_question = re.sub(r'\[MULTIPLE CHOICE\]', '', clean_question, flags=re.IGNORECASE).strip()
    if blooms_level:
        clean_question = re.sub(rf'\[{blooms_level.upper()}\]', '', clean_question, flags=re.IGNORECASE).strip()
    
    return {
        "clean_text": clean_question,
        "marks": marks,
        "needs_diagram": needs_diagram,
        "needs_table": needs_table,
        "is_mcq": is_mcq,
        "blooms_level": blooms_level
    }

def extract_table_data_from_question(question_text: str) -> tuple[str, str]:
    """Extracts markdown or whitespace-separated table data from the lines after the main question."""
    lines = question_text.split('\n')
    table_lines = []
    non_table_lines = []
    in_table = False
    for line in lines:
        # Markdown table or whitespace-separated table
        if re.match(r'^\s*\|.*\|\s*$', line) or re.match(r'^\s*\|?\s*-+\s*\|', line) or re.match(r'^\s*([\w\d\-]+\s+)+[\w\d\-]+\s*$', line):
            table_lines.append(line)
            in_table = True
        elif in_table and (line.strip() == '' or re.match(r'^\s*$', line)):
            # End of table
            in_table = False
        elif in_table:
            table_lines.append(line)
        else:
            non_table_lines.append(line)
    table_data = '\n'.join(table_lines).strip()
    cleaned_question = '\n'.join(non_table_lines).strip()
    return cleaned_question, table_data

def _clean_mcq_format(question_text: str) -> str:
    """
    Ensures the first option of an MCQ is on a new line.
    e.g., '...question?A) option' -> '...question?\nA) option'
    """
    if "[MULTIPLE CHOICE]" not in question_text.upper():
        return question_text

    # This pattern looks for the end of a question stem (e.g., a '?' or a metadata tag like '[5]')
    # followed by whitespace that does NOT contain a newline,
    # and then an option marker (like 'A)', '(B)', or 'C.').
    pattern = re.compile(
        r'([\?\]])'                  # Group 1: The end of the question stem (a '?' or ']')
        r'(\s*)'                     # Group 2: Whitespace
        r'([\[\(]?[A-Da-d][\]\)\.])' # Group 3: The option marker
    )

    match = pattern.search(question_text)

    # If a match is found and there's no newline between the stem and the first option, insert one.
    if match and '\n' not in match.group(2):
        # Replaces '] A)' with ']\nA)'
        return pattern.sub(r'\1\n\2\3', question_text, count=1)

    return question_text

def _parse_paper_text_to_questions(paper_text: str) -> List[str]:
    """
    Parses a raw string of questions into a list of individual questions.
    Handles multi-line questions, especially MCQs.
    """
    questions: List[str] = []
    current_question_lines: List[str] = []
    # Split by newline and filter out empty lines
    lines = [line.strip() for line in paper_text.strip().split('\n') if line.strip()]

    for line in lines:
        # Heuristic to detect start of a new question: presence of marks or metadata tags.
        is_new_question_heuristic = (
            re.search(r'\[\d+\]', line) or
            "[DIAGRAM REQUIRED]" in line.upper() or
            "[TABLE REQUIRED]" in line.upper() or
            "[MULTIPLE CHOICE]" in line.upper()
        )
        
        # An MCQ option line (e.g., "A) ...", "(B)...") should not start a new question.
        is_mcq_option = re.match(r'^\s*([\[\(]?[A-Da-d][\]\)\.])', line)

        # A line is considered the start of a new question if it has question-like metadata
        # AND it is not an MCQ option line.
        if is_new_question_heuristic and not is_mcq_option:
            if current_question_lines:
                question_block = '\n'.join(current_question_lines)
                questions.append(_clean_mcq_format(question_block))
            current_question_lines = [line]
        else:
            current_question_lines.append(line)
            
    # Add the last assembled question to the list
    if current_question_lines:
        question_block = '\n'.join(current_question_lines)
        questions.append(_clean_mcq_format(question_block))
        
    return questions

def format_mcq_question(question_text: str) -> str:
    """Format multiple choice questions with proper LaTeX."""
    logger.debug("Formatting MCQ question")
    parts = question_text.split('\n')
    stem = parts[0].strip()
    options = []

    # Accept A), A., [A], etc., but never A\)
    option_pattern = re.compile(r'^\s*[\[\(]?([A-Da-d])[\]\)\.]?\s*(.*)$')
    for part in parts[1:]:
        match = option_pattern.match(part.strip())
        if match:
            letter = match.group(1).upper()
            text = match.group(2)
            options.append((letter, text))

    if not options:
        return f"\\item {latex_escape(stem)}"

    formatted = f"\\item {latex_escape(stem)}\n"
    formatted += "\\begin{enumerate}[label=\\textbf{\\Alph*}, itemsep=0.5ex, leftmargin=*]\n"
    for letter, text in options:
        # Sanitize text for LaTeX
        formatted += f"    \\item {latex_escape(text)}\n"
    formatted += "\\end{enumerate}"

    return formatted

# Add a helper to get the strict diagram prompt
def get_strict_diagram_prompt(question_text: Optional[str], subject: Optional[str] = None, grade: Optional[str] = None) -> str:
    """Generate a strict prompt for diagram generation."""
    context = ""
    if subject:
        context += f"Subject: {subject}. "
    if grade:
        context += f"Grade: {grade}. "
    return (
        f"{context}Generate a clean, contextually accurate diagram or illustration relevant to the following question for a school exam paper. "
        "Do NOT include any text, labels, or explanations in the image, except for essential diagram indicators (such as A, B, 1, 2, etc.), mathematical symbols, or blank lines. Only draw the diagram or illustration itself.\nQuestion: " + (question_text or "")
    )

def process_question(q: str, q_idx: int = 1, include_images: bool = True, subject: Optional[str] = None, grade: Optional[str] = None) -> str:
    """Process individual question with proper LaTeX formatting, optionally including images for diagrams. Enhanced: always generate diagrams, clean table rendering, no placeholders."""
    try:
        logger.debug(f"Processing question: {q[:50]}...")
        metadata = extract_metadata(q)
        clean_q = metadata["clean_text"]
        marks = metadata["marks"]
        needs_diagram = metadata["needs_diagram"]
        needs_table = metadata["needs_table"]
        is_mcq = metadata["is_mcq"]
        table_data: Optional[str] = None
        # Extract table data if table is required
        if needs_table:
            clean_q, table_data = extract_table_data_from_question(clean_q)
        # MCQ formatting
        if is_mcq:
            formatted_q = format_mcq_question(clean_q)
        else:
            processed_q = latex_escape(clean_q)
            formatted_q = f"\\item {processed_q}"
        marks_text = f"\\hfill \\textbf{{({marks} marks)}}" if marks != "0" else ""
        formatted_q += marks_text + "\n"
        # Diagrams: always generate, retry up to 3 times
        if needs_diagram:
            if include_images:
                logger.info(f"[IMAGE] Image generation enabled for question {q_idx}: {clean_q[:50]}...")
                q_hash = hashlib.md5(clean_q.encode('utf-8')).hexdigest()[:10]
                image_filename = f"diagram_{q_hash}.png"
                image_path = os.path.join(UPLOAD_DIR, image_filename)
                latex_image_path = f"{UPLOAD_DIR}/{image_filename}"
                default_prompt = get_strict_diagram_prompt(clean_q, subject=subject, grade=grade)
                
                attempts = 0
                while not os.path.exists(image_path) and attempts < 3:
                    try:
                        logger.info(f"[GEN] Generating diagram for question {q_idx} (attempt {attempts + 1}/3)...")
                        result = generate_diagram_image(default_prompt, output_filename=image_path)
                        if result and os.path.exists(image_path):
                            logger.info(f"[OK] Diagram generated successfully for question {q_idx}: {image_filename}")
                            break
                        else:
                            logger.warning(f"[WARN] Diagram generation attempt {attempts + 1} failed for question {q_idx}")
                    except Exception as e:
                        logger.error(f"[ERROR] Diagram generation error for question {q_idx}: {e}")
                    attempts += 1
                    if not os.path.exists(image_path) and attempts < 3:
                        time.sleep(1.5 * attempts)  # Exponential backoff
                
                if not os.path.exists(image_path):
                    logger.error(f"[ERROR] Failed to generate diagram after 3 attempts for question {q_idx}: {clean_q[:50]}...")
                    raise RuntimeError(f"Failed to generate diagram for question: {clean_q}")
                
                # Use triple-quoted string for LaTeX block, no literal \n
                formatted_q += rf'''
\vspace{{0.5cm}}
\begin{{center}}
\includegraphics[width=0.7\linewidth]{{{latex_image_path}}}
\end{{center}}
\vspace{{0.5cm}}
'''.replace("\n", "\n")
            else:
                logger.info(f"[INFO] Question {q_idx} needs diagram but image generation is disabled")
        else:
            logger.debug(f"[DEBUG] Question {q_idx} does not require diagram")
        # Table: only one, after question text, never markdown
        if needs_table:
            table_code = generate_table_latex_from_question(clean_q, table_data=table_data or "")
            if not table_code or "\\begin{tabular}" not in table_code:
                logger.error(f"Failed to generate LaTeX table for question: {clean_q}")
                raise RuntimeError(f"Failed to generate LaTeX table for question: {clean_q}")
            # Use triple-quoted string for LaTeX block, no literal \n
                formatted_q += f"\n\\vspace{{0.5cm}}\n{table_code}\n\\vspace{{0.5cm}}\n"
        return formatted_q.replace("\\n", "\n")
    except Exception as e:
        logger.error(f"Error processing question: {e}\n{traceback.format_exc()}")
        raise

def format_questions(paper_text: str, include_images: bool = True, subject: Optional[str] = None, grade: Optional[str] = None) -> str:
    """Format all questions with proper numbering and spacing, optionally including images for diagrams."""
    logger.info("Formatting questions for LaTeX")
    questions = _parse_paper_text_to_questions(paper_text)
    formatted_questions = []
    
    for i, q in enumerate(questions, 1):
        try:
            formatted = process_question(q, q_idx=i, include_images=include_images, subject=subject, grade=grade)
            formatted_questions.append(formatted)
        except Exception as e:
            logger.error(f"Error formatting question {i}: {e}")
            formatted_questions.append(f"\\item Error formatting question {i}")
    
    return "\n".join(formatted_questions)

def generate_questions_for_paper(grade: str, subject: str, total_marks: int, difficulty_split: dict, num_questions: int, board: str, blooms_levels: list, custom_instructions: str, syllabus_text: Optional[str] = None, sample_text: Optional[str] = None) -> str:
    """Generate questions using Gemini API with custom instructions."""
    logger.info(f"Generating questions for Grade {grade} {subject} ({board})")
    blooms_str = ", ".join(blooms_levels)
    prompt = rf"""
Generate exactly {num_questions} {board}-style questions for Grade {grade} {subject}, totaling {total_marks} marks.
Use Bloom's taxonomy levels: {blooms_str}.

Key Requirements:
1. Difficulty Distribution:
   - Easy: {difficulty_split['easy']}% (Recall, Understand)
   - Medium: {difficulty_split['medium']}% (Apply, Analyze)
   - Hard: {difficulty_split['hard']}% (Evaluate, Create, Synthesize)

2. Question Types:
   - Short answer
   - Long answer
   - Very long answer (if applicable)
   - Fill in the blanks (if applicable)
   - True/False (if applicable)
   - Matching (if applicable)
   - Numerical problems (if applicable)
   - Multiple choice (if applicable) - MUST start with [MULTIPLE CHOICE]
   - Diagram-based (where appropriate) - MUST include [DIAGRAM REQUIRED]
   - Table-based (where appropriate) - MUST include [TABLE REQUIRED]
   - Case study (for higher grades)

3. Formatting Rules:
   - Each question must end with marks in square brackets like [2], [5]
   - For diagram questions, include: "[DIAGRAM REQUIRED]"
   - For table questions, include: "[TABLE REQUIRED]"
   - For multiple choice questions, start with: "[MULTIPLE CHOICE]"
   - One question per line, no numbering
   - Use LaTeX formatting for math: $E=mc^2$
   - For chemical equations: \\ce{{H2O}}
   - For units: \\SI{{5}}{{\\meter\\per\\second}}
   - For percentages: 75\\%
   - For currency: Rs. 150 or \\$150

4. Content Guidelines:
   - Cover major syllabus topics
   - Include real-world application questions
   - Use grade appropriate language
   - Vary question types appropriately
   - Ensure that around 10% of questions are multiple choice. MCQs should always be at the start of the paper. 
     Format for MCQs:
        [MULTIPLE CHOICE] Question text [1] [Remember]
        [A] Option A
        [B] Option B
        [C] Option C
        [D] Option D

5. Critical Thinking Focus:
   - Ensure proper difficulty progression
   - No additional text or explanations
   - Prioritize higher-order thinking skills
   - Include synthesis-based questions, data analysis, and scenario evaluation

6. CUSTOM INSTRUCTIONS:
{custom_instructions}

Sample Formats:
- "State the law of conservation of energy. [1] [Remember]"
- "Solve for x: $2x + 5 = 15$ showing all steps. [2] [Apply]"
- "Explain the process of photosynthesis with a labeled diagram. [5] [Understand] [DIAGRAM REQUIRED]"
- "Analyze the given economic data and answer the questions: [TABLE REQUIRED] [4] [Analyze]"
- "Compare and contrast mitosis and meiosis. [3] [Evaluate]"
- "[MULTIPLE CHOICE] Which of the following is a renewable resource? [1] [Remember]
        [A] Coal
        [B] Solar
        [C] Natural Gas
        [D] Nuclear"

Syllabus Context (Use only this syllabus as your knowledge base):
{syllabus_text if syllabus_text else 'No specific syllabus provided'}

Sample Reference / Blueprint (Use this as your guide. If sample paper, replicate the same format):
{sample_text if sample_text else 'No sample papers provided'}
"""
    try:
        logger.info("Calling Gemini API for question generation")
        response = None
        try:
            if client and hasattr(client, 'models'):
                # Using new genai client
                response = client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_modalities=['TEXT'])
                )
            elif GENAI_AVAILABLE:
                # Using standard google.generativeai
                model = genai.GenerativeModel(GEMINI_MODEL)
                response = model.generate_content(prompt)
            else:
                logger.error("Google Generative AI not available")
                return ""
        except Exception as e:
            logger.error(f"Gemini API call failed: {e}")
            return ""
        text = None
        try:
            if response and hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                content = getattr(candidate, 'content', None)
                parts = getattr(content, 'parts', None)
                if parts and hasattr(parts[0], 'text'):
                    text = parts[0].text.strip()
        except Exception as e:
            logger.error(f"Error parsing Gemini response: {e}")
            text = None
        logger.info("Successfully generated questions")
        return text or ""
    except Exception as e:
        logger.error(f"Question generation error: {e}\n{traceback.format_exc()}")
        return f"Error generating questions: {e}"

def compile_latex_to_pdf(tex_path: str, pdf_path: str) -> tuple[bool, str | None]:
    """Enhanced LaTeX compilation with multiple fallback strategies for foolproof compilation."""
    logger.info(f"Compiling LaTeX to PDF: {tex_path}")
    
    try:
        # Strategy 1: Try improved compiler from latex_fixes
        try:
            from latex_fixes import compile_latex_to_pdf_improved
            success, error = compile_latex_to_pdf_improved(tex_path, pdf_path)
            if success:
                logger.info("LaTeX compilation successful using latex_fixes module")
                return True, None
            else:
                logger.warning("latex_fixes compilation failed, trying fallback strategies...")
        except ImportError:
            logger.warning("latex_fixes module not available, using fallback strategies...")
        
        # Strategy 2: Try standard compilation with enhanced processing
        try:
            result = subprocess.run([
                'pdflatex', '-interaction=nonstopmode', '-halt-on-error',
                '-output-directory', os.path.dirname(tex_path), tex_path
            ], capture_output=True, text=True, timeout=120)
            
            if result.returncode == 0 and os.path.exists(pdf_path):
                logger.info("Standard LaTeX compilation successful")
                return True, None
            else:
                logger.warning("Standard compilation failed, trying fallback strategies...")
        except Exception as e:
            logger.warning(f"Standard compilation error: {e}")
        
        # Strategy 3: Try fallback compilation
        success, error = _compile_latex_fallback(tex_path, pdf_path)
        if success:
            logger.info("Fallback LaTeX compilation successful")
            return True, None
        
        # Strategy 4: Try minimal template compilation
        success, error = _compile_latex_minimal(tex_path, pdf_path)
        if success:
            logger.info("Minimal template LaTeX compilation successful")
            return True, None
        
        # Strategy 5: Try basic template compilation (last resort)
        success, error = _compile_latex_basic(tex_path, pdf_path)
        if success:
            logger.info("Basic template LaTeX compilation successful")
            return True, None
        
        # All strategies failed
        logger.error("All LaTeX compilation strategies failed")
        return False, f"All compilation strategies failed. Last error: {error}"
        
    except Exception as e:
        logger.error(f"Unexpected error in LaTeX compilation: {e}")
        return False, str(e)

def _compile_latex_fallback(tex_path: str, pdf_path: str) -> tuple[bool, str | None]:
    """Fallback LaTeX compilation with basic error handling."""
    logger.info(f"Using fallback LaTeX compilation: {tex_path}")
    error_log = None
    max_attempts = 3
    success = False
    
    # Apply comprehensive fixes to the LaTeX file
    try:
        with open(tex_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Fix common LaTeX issues
        content = re.sub(r'\\si\{([^}]*)\}', r'\\text{\1}', content)
        content = re.sub(r'\\SI\{([^}]*)\}\{([^}]*)\}', r'\1\\text{ \2}', content)
        content = re.sub(r'\$\s*\$', '', content)  # Remove empty math
        content = re.sub(r'(?<!\\)&', r'\\&', content)  # Escape unescaped &
        content = re.sub(r'(?<!\\)%', r'\\%', content)  # Escape unescaped %
        content = re.sub(r'(?<!\\)#', r'\\#', content)  # Escape unescaped #
        content = re.sub(r'(?<!\\)\$', r'\\$', content)  # Escape unescaped $
        content = re.sub(r'(?<!\\)_', r'\\_', content)  # Escape unescaped _
        content = re.sub(r'(?<!\\)\^', r'\\textasciicircum', content)  # Escape unescaped ^
        
        # Fix broken LaTeX commands
        content = re.sub(r'\\begin\{([^}]+)\}([^\\]*?)\\end\{([^}]+)\}', 
                        lambda m: f'\\begin{{{m.group(1)}}}{m.group(2)}\\end{{{m.group(1)}}}' 
                        if m.group(1) == m.group(3) else m.group(0), content)
        
        # Remove problematic packages if they exist
        content = re.sub(r'\\usepackage\{siunitx\}', '', content)
        content = re.sub(r'\\usepackage\{chemformula\}', '', content)
        content = re.sub(r'\\usepackage\{mhchem\}', '', content)
        content = re.sub(r'\\usepackage\[.*?\]\{mhchem\}', '', content)
        
        with open(tex_path, 'w', encoding='utf-8') as f:
            f.write(content)
            
    except Exception as fix_error:
        logger.warning(f"Could not apply basic fixes: {fix_error}")

    for attempt in range(1, max_attempts + 1):
        try:
            result = subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", 
                 "-output-directory", os.path.dirname(tex_path), tex_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=120,
                text=True
            )
            
            if os.path.exists(pdf_path):
                logger.info("PDF generated successfully")
                success = True
                break
            else:
                error_log = f"Attempt {attempt}: PDF not generated"
                logger.warning(error_log)
        except subprocess.TimeoutExpired:
            error_log = f"Attempt {attempt}: Compilation timed out"
            logger.warning(error_log)
        except subprocess.CalledProcessError as e:
            error_log = f"Attempt {attempt}: LaTeX error\n{e.stderr}\n{e.stdout}"
            logger.error(error_log)
        except Exception as e:
            error_log = f"Attempt {attempt}: Unexpected error: {str(e)}"
            logger.error(error_log)

    # Clean up auxiliary files
    base_path = os.path.splitext(pdf_path)[0]
    for ext in ['.aux', '.log', '.out', '.toc', '.lof', '.lot']:
        aux_file = f"{base_path}{ext}"
        if os.path.exists(aux_file):
            try:
                os.remove(aux_file)
            except Exception:
                pass

    return success, error_log

def _compile_latex_minimal(tex_path: str, pdf_path: str) -> tuple[bool, str | None]:
    """Compile LaTeX with minimal template for maximum compatibility."""
    try:
        logger.info("Trying minimal LaTeX template compilation...")
        
        # Read original content
        with open(tex_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract content between \begin{document} and \end{document}
        doc_match = re.search(r'\\begin\{document\}(.*?)\\end\{document\}', content, re.DOTALL)
        if not doc_match:
            return False, "Could not extract document content"
        
        body_content = doc_match.group(1)
        
        # Create minimal LaTeX template
        minimal_template = r"""\documentclass[12pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage[a4paper, margin=1in]{geometry}
\usepackage{enumitem}
\usepackage{xcolor}
\usepackage{multicol}
\usepackage{tcolorbox}
\usepackage{tikz}
\usetikzlibrary{calc, shapes.geometric, arrows, positioning}

% Custom commands for compatibility
\newcommand{\si}[1]{\text{#1}}
\newcommand{\SI}[2]{#1\text{ #2}}
\newcommand{\num}[1]{#1}
\newcommand{\ang}[1]{#1°}
\newcommand{\degree}{°}
\newcommand{\celsius}{°C}
\newcommand{\fahrenheit}{°F}
\newcommand{\kelvin}{K}
\newcommand{\ohm}{Ω}
\newcommand{\micro}{μ}
\newcommand{\per}{/}

\begin{document}
"""
        
        minimal_content = minimal_template + body_content + r"\end{document}"
        
        # Write minimal version
        minimal_tex_path = tex_path.replace('.tex', '_minimal.tex')
        with open(minimal_tex_path, 'w', encoding='utf-8') as f:
            f.write(minimal_content)
        
        # Try to compile minimal version
        result = subprocess.run([
            'pdflatex', '-interaction=nonstopmode', '-halt-on-error',
            '-output-directory', os.path.dirname(minimal_tex_path), minimal_tex_path
        ], capture_output=True, text=True, timeout=120)
        
        if result.returncode == 0:
            # Copy the generated PDF
            minimal_pdf = minimal_tex_path.replace('.tex', '.pdf')
            if os.path.exists(minimal_pdf):
                import shutil
                shutil.copy2(minimal_pdf, pdf_path)
                os.remove(minimal_tex_path)
                os.remove(minimal_pdf)
                logger.info("Minimal LaTeX compilation successful")
                return True, None
        
        # Clean up
        if os.path.exists(minimal_tex_path):
            os.remove(minimal_tex_path)
        
        return False, "Minimal compilation failed"
        
    except Exception as e:
        logger.error(f"Error in minimal LaTeX compilation: {e}")
        return False, str(e)

def _compile_latex_basic(tex_path: str, pdf_path: str) -> tuple[bool, str | None]:
    """Compile LaTeX with basic template as last resort."""
    try:
        logger.info("Trying basic LaTeX template compilation...")
        
        # Read original content and extract questions
        with open(tex_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract content between enumerate tags or just use the body
        enum_match = re.search(r'\\begin\{enumerate\}(.*?)\\end\{enumerate\}', content, re.DOTALL)
        if enum_match:
            questions_content = enum_match.group(1)
        else:
            # Try to extract from document body
            doc_match = re.search(r'\\begin\{document\}(.*?)\\end\{document\}', content, re.DOTALL)
            if doc_match:
                questions_content = doc_match.group(1)
            else:
                questions_content = "No questions found"
        
        # Clean up the content
        questions_content = re.sub(r'\\[a-zA-Z]+\{[^}]*\}', '', questions_content)  # Remove complex commands
        questions_content = re.sub(r'\\[a-zA-Z]+', '', questions_content)  # Remove simple commands
        questions_content = re.sub(r'\{[^}]*\}', '', questions_content)  # Remove braces
        questions_content = re.sub(r'[\\$%#&_^]', '', questions_content)  # Remove special chars
        
        # Create ultra-basic template
        basic_template = f"""\\documentclass{{article}}
\\usepackage[utf8]{{inputenc}}
\\usepackage{{amsmath}}
\\usepackage{{geometry}}
\\geometry{{a4paper, margin=1in}}

\\begin{{document}}

\\begin{{center}}
\\textbf{{Question Paper}}
\\end{{center}}

\\begin{{enumerate}}
{questions_content}
\\end{{enumerate}}

\\end{{document}}
"""
        
        # Write basic version
        basic_tex_path = tex_path.replace('.tex', '_basic.tex')
        with open(basic_tex_path, 'w', encoding='utf-8') as f:
            f.write(basic_template)
        
        # Try to compile basic version
        result = subprocess.run([
            'pdflatex', '-interaction=nonstopmode',
            '-output-directory', os.path.dirname(basic_tex_path), basic_tex_path
        ], capture_output=True, text=True, timeout=60)
        
        if result.returncode == 0:
            # Copy the generated PDF
            basic_pdf = basic_tex_path.replace('.tex', '.pdf')
            if os.path.exists(basic_pdf):
                import shutil
                shutil.copy2(basic_pdf, pdf_path)
                os.remove(basic_tex_path)
                os.remove(basic_pdf)
                logger.info("Basic LaTeX compilation successful")
                return True, None
        
        # Clean up
        if os.path.exists(basic_tex_path):
            os.remove(basic_tex_path)
        
        return False, "Basic compilation failed"
        logger.info("Trying basic LaTeX template compilation...")
        
        # Read original content
        with open(tex_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract content between \begin{document} and \end{document}
        doc_match = re.search(r'\\begin\{document\}(.*?)\\end\{document\}', content, re.DOTALL)
        if not doc_match:
            return False, "Could not extract document content"
        
        body_content = doc_match.group(1)
        
        # Create basic LaTeX template
        basic_template = r"""\documentclass[12pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{amsmath}
\usepackage{graphicx}
\usepackage[a4paper, margin=1in]{geometry}
\usepackage{enumitem}

\begin{document}
"""
        
        basic_content = basic_template + body_content + r"\end{document}"
        
        # Write basic version
        basic_tex_path = tex_path.replace('.tex', '_basic.tex')
        with open(basic_tex_path, 'w', encoding='utf-8') as f:
            f.write(basic_content)
        
        # Try to compile basic version
        result = subprocess.run([
            'pdflatex', '-interaction=nonstopmode', '-halt-on-error',
            '-output-directory', os.path.dirname(basic_tex_path), basic_tex_path
        ], capture_output=True, text=True, timeout=120)
        
        if result.returncode == 0:
            # Copy the generated PDF
            basic_pdf = basic_tex_path.replace('.tex', '.pdf')
            if os.path.exists(basic_pdf):
                import shutil
                shutil.copy2(basic_pdf, pdf_path)
                os.remove(basic_tex_path)
                os.remove(basic_pdf)
                logger.info("Basic LaTeX compilation successful")
                return True, None
        
        # Clean up
        if os.path.exists(basic_tex_path):
            os.remove(basic_tex_path)
        
        return False, "Basic compilation failed"
        
    except Exception as e:
        logger.error(f"Error in basic LaTeX compilation: {e}")
        return False, str(e)

def fix_invalid_siunitx_units(latex: str) -> str:
    r"""Replace invalid SIunitx units (e.g., \meter) with valid abbreviations (e.g., m) in LaTeX code."""
    # Map of invalid to valid units
    unit_map = {
        r'\\meter': 'm',
        r'\\centimeter': 'cm',
        r'\\millimeter': 'mm',
        r'\\kilometer': 'km',
        r'\\gram': 'g',
        r'\\kilogram': 'kg',
        r'\\second': 's',
        r'\\minute': 'min',
        r'\\hour': 'h',
        r'\\ampere': 'A',
        r'\\kelvin': 'K',
        r'\\mole': 'mol',
        r'\\candela': 'cd',
        r'\\liter': 'L',
        r'\\litre': 'L',
        r'\\newton': 'N',
        r'\\joule': 'J',
        r'\\watt': 'W',
        r'\\pascal': 'Pa',
        r'\\coulomb': 'C',
        r'\\volt': 'V',
        r'\\siemens': 'S',
        r'\\weber': 'Wb',
        r'\\tesla': 'T',
        r'\\henry': 'H',
        r'\\lumen': 'lm',
        r'\\lux': 'lx',
        r'\\becquerel': 'Bq',
        r'\\gray': 'Gy',
        r'\\sievert': 'Sv',
        r'\\katal': 'kat',
    }
    for bad, good in unit_map.items():
        if re.search(bad, latex):
            logger.warning(f"Replacing invalid SIunitx unit {bad} with {good} in LaTeX output.")
            latex = re.sub(bad, lambda m: good, latex)
    
    # Additional fixes for common math symbols
    math_fixes = {
        r'\\times': '×',
        r'\\div': '÷',
        r'\\cdot': '·',
        r'\\pm': '±',
        r'\\mp': '∓',
        r'\\leq': '≤',
        r'\\geq': '≥',
        r'\\neq': '≠',
        r'\\approx': '≈',
        r'\\equiv': '≡',
        r'\\sim': '∼',
        r'\\simeq': '≃',
        r'\\cong': '≅',
        r'\\propto': '∝',
        r'\\ll': '≪',
        r'\\gg': '≫',
        r'\\infty': '∞',
        r'\\partial': '∂',
        r'\\nabla': '∇',
        r'\\forall': '∀',
        r'\\exists': '∃',
        r'\\nexists': '∄',
        r'\\in': '∈',
        r'\\notin': '∉',
        r'\\ni': '∋',
        r'\\subset': '⊂',
        r'\\supset': '⊃',
        r'\\subseteq': '⊆',
        r'\\supseteq': '⊇',
        r'\\cup': '∪',
        r'\\cap': '∩',
        r'\\emptyset': '∅',
        r'\\varnothing': '∅',
    }
    
    for pattern, replacement in math_fixes.items():
        latex = re.sub(pattern, replacement, latex)
    
    return latex

def fix_split_latex_commands(latex: str) -> str:
    r"""Fixes split LaTeX commands like \c e{...} -> \ce{...}, \s i{...} -> \si{...}, etc."""
    # List of (pattern, replacement) for common LaTeX commands that Gemini may split
    patterns = [
        (r'\\c\s+e\s*{', r'\\ce{'),
        (r'\\s\s+i\s*{', r'\\si{'),
        (r'\\S\s+I\s*{', r'\\SI{'),
        (r'\\f\s+r\s+a\s+c\s+t\s+i\s+o\s+n\s*{', r'\\fraction{'),
        (r'\\b\s+e\s+g\s+i\s+n\s*{', r'\\begin{'),
        (r'\\e\s+n\s+d\s*{', r'\\end{'),
        # Add more as needed
    ]
    for pat, repl in patterns:
        if re.search(pat, latex):
            logger.warning(f"Fixing split LaTeX command: {pat} -> {repl}")
            latex = re.sub(pat, repl, latex)
    return latex

def fix_split_siunitx_macros(latex: str) -> str:
    r"""Replace split SIunitx macros like \centi\m with cm, \milli\m with mm, etc."""
    si_prefixes = [
        ('centi', 'c'),
        ('milli', 'm'),
        ('kilo', 'k'),
        ('micro', 'u'),
        ('nano', 'n'),
        ('deci', 'd'),
        ('deka', 'da'),
        ('mega', 'M'),
        ('giga', 'G'),
        ('tera', 'T'),
        ('pico', 'p'),
        ('femto', 'f'),
        ('atto', 'a'),
        ('zepto', 'z'),
        ('yocto', 'y'),
    ]
    si_units = [
        ('m', 'm'),
        ('g', 'g'),
        ('s', 's'),
        ('A', 'A'),
        ('K', 'K'),
        ('mol', 'mol'),
        ('cd', 'cd'),
        ('L', 'L'),
        ('N', 'N'),
        ('J', 'J'),
        ('W', 'W'),
        ('Pa', 'Pa'),
        ('C', 'C'),
        ('V', 'V'),
        ('F', 'F'),
        ('ohm', '\\Omega'),
        ('S', 'S'),
        ('Wb', 'Wb'),
        ('T', 'T'),
        ('H', 'H'),
        ('lm', 'lm'),
        ('lx', 'lx'),
        ('Bq', 'Bq'),
        ('Gy', 'Gy'),
        ('Sv', 'Sv'),
        ('kat', 'kat'),
    ]
    for prefix, p_abbr in si_prefixes:
        for unit, u_abbr in si_units:
            pattern = rf'\\{prefix}\s*\\{unit}'
            replacement = p_abbr + u_abbr
            if re.search(pattern, latex):
                logger.warning(f"Replacing split SIunitx macro {pattern} with {replacement} in LaTeX output.")
                latex = re.sub(pattern, replacement, latex)
    return latex

def fix_siunitx_braces(latex: str) -> str:
    r"""Replace \SI{...}{\cm} with \SI{...}{cm} and \si{\cm} with \si{cm}."""
    latex = re.sub(r'(\\SI\s*{[^}]+}{)\\([a-zA-Z]+)}', r'\1\2}', latex)
    latex = re.sub(r'(\\si\s*{)\\([a-zA-Z]+)}', r'\1\2}', latex)
    return latex

# Whitelist of allowed LaTeX macros (add more as needed)
ALLOWED_LATEX_MACROS = set([
    'SI', 'si', 'ce', 'frac', 'sqrt', 'textbf', 'textit', 'underline', 'begin', 'end',
    'includegraphics', 'vspace', 'hspace', 'caption', 'label', 'toprule', 'midrule', 'bottomrule',
    'text', 'Omega', 'cdot', 'ldots', 'dots', 'left', 'right', 'sum', 'int', 'cdots', 'leq', 'geq',
    'times', 'div', 'pm', 'mp', 'neq', 'approx', 'sim', 'to', 'infty', 'mathbb', 'mathcal', 'mathscr',
    'mathrm', 'mathbf', 'mathit', 'mathsf', 'mathtt', 'mathcal', 'mathbb', 'mathfrak', 'mathring', 'mathaccent', 'mathop',
    'mathrel', 'mathbin', 'mathpunct', 'mathord', 'mathclose', 'mathopen', 'mathinner', 'mathop',
    'mathchoice', 'displaystyle', 'textstyle', 'scriptstyle', 'scriptscriptstyle', 'overline', 'underline',
    'overbrace', 'underbrace', 'overrightarrow', 'overleftarrow', 'overleftrightarrow', 'overrightarrow',
    'overleftarrow', 'overleftrightarrow', 'overbrace', 'underbrace', 'overline', 'underline', 'left',
    'right', 'big', 'Big', 'bigg', 'Bigg', '!', ',', '.', ':', ';', '?', ' ', 'quad', 'qquad',
    'dots', 'ldots', 'cdots', 'vdots', 'ddots', 'hline', 'cline', 'multicolumn', 'multirow', 'array',
    'tabular', 'table', 'center', 'flushleft', 'flushright', 'item', 'itemize', 'enumerate', 'description',
    'section', 'subsection', 'subsubsection', 'paragraph', 'subparagraph', 'part', 'chapter', 'title',
    'author', 'date', 'maketitle', 'tableofcontents', 'listoffigures', 'listoftables', 'footnote', 'thanks',
    'appendix', 'bibliography', 'bibitem', 'cite', 'ref', 'pageref', 'label', 'url', 'href', 'include',
    'input', 'newcommand', 'renewcommand', 'providecommand', 'DeclareMathOperator', 'DeclareMathOperator*',
    'setlength', 'addtolength', 'settowidth', 'setcounter', 'addtocounter', 'stepcounter', 'refstepcounter',
    'value', 'the', 'arabic', 'roman', 'Roman', 'alph', 'Alph', 'fnsymbol', 'pagenumbering', 'thispagestyle',
    'pagestyle', 'markright', 'markboth', 'cleardoublepage', 'clearpage', 'newpage', 'linebreak', 'nolinebreak',
    'pagebreak', 'nopagebreak', 'enlargethispage', 'sloppy', 'fussy', 'protect', 'hyphenation', 'mbox', 'fbox',
    'framebox', 'parbox', 'rule', 'raisebox', 'makebox', 'phantom', 'vphantom', 'hphantom', 'smash', 'strut',
    'mathstrut', 'mathclap', 'mathllap', 'mathrlap', 'mathclap', 'mathllap', 'mathrlap', 'mathclap', 'mathllap', 'mathrlap',
    # Add standard macros used in templates:
    'linewidth', 'hfill', 'vfill', 'noindent', 'vspace', 'hspace', 'textwidth', 'Large', 'small', 'tiny', 'normalsize', 'large', 'footnotesize', 'scriptsize', 'centering', 'raggedright', 'raggedleft', 'flushright', 'flushleft', 'bfseries', 'itshape', 'scshape', 'rmfamily', 'sffamily', 'ttfamily', 'upshape', 'slshape', 'mdseries', 'rm', 'sf', 'tt', 'bf', 'it', 'sc', 'sl', 'em', 'cal', 'mit', 'mathrm', 'mathbf', 'mathit', 'mathsf', 'mathtt', 'mathcal', 'mathbb', 'mathfrak', 'mathscr',
])

def sanitize_latex_macros(latex: str) -> str:
    """Comment out or remove any LaTeX macro not in the whitelist."""
    def macro_replacer(match):
        macro = match.group(1)
        if macro in ALLOWED_LATEX_MACROS:
            return '\\' + macro
        else:
            logger.warning(f"Commenting out unknown LaTeX macro: \\{macro}")
            return f'%\\{macro}'
    # Match \macro (not followed by a letter, to avoid partial matches)
    return re.sub(r'\\([a-zA-Z]+)(?![a-zA-Z])', macro_replacer, latex)

def escape_latex_special_chars(latex: str) -> str:
    """Escape _, &, %, #, etc. outside math mode."""
    # This is a simple version; for full robustness, use a LaTeX parser.
    # Only escape outside $...$ math mode.
    def replacer(match):
        text = match.group(0)
        text = text.replace('&', '\\&')
        text = text.replace('%', '\\%')
        text = text.replace('#', '\\#')
        text = text.replace('_', '\\_')
        return text
    # Escape in non-math text
    return re.sub(r'([^$]+)', replacer, latex)

def remove_double_backslashes_in_text(latex: str) -> str:
    """Remove double backslashes in text (not in tables or math)."""
    # Remove \\ not followed by hline, begin, end, or in math mode
    return re.sub(r'\\\\(?!hline|begin|end|[a-zA-Z])', '', latex)

def clean_siunitx_units(latex: str) -> str:
    r"""
    Clean SIunitx units in \SI and \si macros:
    - Replace \ohm with \Omega, \newton with N, etc. inside the unit argument only.
    - Do NOT remove backslashes from valid SIunitx macros.
    - Do NOT touch the value argument.
    """
    # Map of LaTeX SIunitx macros to their correct forms
    unit_map = {
        r'\\ohm': r'\\Omega',
        r'\\newton': 'N',
        r'\\meter': 'm',
        r'\\centimeter': 'cm',
        r'\\millimeter': 'mm',
        r'\\kilometer': 'km',
        r'\\gram': 'g',
        r'\\kilogram': 'kg',
        r'\\second': 's',
        r'\\minute': 'min',
        r'\\hour': 'h',
        r'\\ampere': 'A',
        r'\\kelvin': 'K',
        r'\\mole': 'mol',
        r'\\candela': 'cd',
        r'\\liter': 'L',
        r'\\litre': 'L',
        r'\\joule': 'J',
        r'\\watt': 'W',
        r'\\pascal': 'Pa',
        r'\\coulomb': 'C',
        r'\\volt': 'V',
        r'\\siemens': 'S',
        r'\\weber': 'Wb',
        r'\\tesla': 'T',
        r'\\henry': 'H',
        r'\\lumen': 'lm',
        r'\\lux': 'lx',
        r'\\becquerel': 'Bq',
        r'\\gray': 'Gy',
        r'\\sievert': 'Sv',
        r'\\katal': 'kat',
    }
    # Fix units in \SI{...}{...}
    def si_replacer(match):
        value = match.group(1)
        unit = match.group(2)
        for bad, good in unit_map.items():
            unit = re.sub(bad, good, unit)
        return f'\\SI{{{value}}}{{{unit}}}'
    latex = re.sub(r'\\SI\s*{([^}]+)}{([^}]+)}', si_replacer, latex)
    # Fix units in \si{...}
    def si_only_replacer(match):
        unit = match.group(1)
        for bad, good in unit_map.items():
            unit = re.sub(bad, good, unit)
        return f'\\si{{{unit}}}'
    latex = re.sub(r'\\si\s*{([^}]+)}', si_only_replacer, latex)
    return latex

def enhanced_latex_processing(latex: str) -> str:
    """Enhanced LaTeX processing for foolproof compilation."""
    try:
        logger.info("Starting enhanced LaTeX processing...")
        
        # Step 1: Fix fractions and roots
        latex = re.sub(r'\\frac\{([^}]*)\}\{([^}]*)\}', r'(\1)/(\2)', latex)
        latex = re.sub(r'\\sqrt\{([^}]*)\}', r'√(\1)', latex)
        latex = re.sub(r'\\sqrt\[([^\]]*)\]\{([^}]*)\}', r'\1√(\2)', latex)
        
        # Step 2: Fix superscripts and subscripts
        latex = re.sub(r'\^\{([^}]*)\}', r'^(\1)', latex)
        latex = re.sub(r'\_\{([^}]*)\}', r'_(\1)', latex)
        
        # Step 3: Fix common math symbols that cause issues
        math_symbols = {
            r'\\alpha': 'α', r'\\beta': 'β', r'\\gamma': 'γ', r'\\delta': 'δ',
            r'\\epsilon': 'ε', r'\\zeta': 'ζ', r'\\eta': 'η', r'\\theta': 'θ',
            r'\\lambda': 'λ', r'\\mu': 'μ', r'\\nu': 'ν', r'\\xi': 'ξ',
            r'\\pi': 'π', r'\\rho': 'ρ', r'\\sigma': 'σ', r'\\tau': 'τ',
            r'\\phi': 'φ', r'\\chi': 'χ', r'\\psi': 'ψ', r'\\omega': 'ω',
            r'\\Gamma': 'Γ', r'\\Delta': 'Δ', r'\\Theta': 'Θ', r'\\Lambda': 'Λ',
            r'\\Xi': 'Ξ', r'\\Pi': 'Π', r'\\Sigma': 'Σ', r'\\Upsilon': 'Υ',
            r'\\Phi': 'Φ', r'\\Psi': 'Ψ', r'\\Omega': 'Ω',
        }
        
        for pattern, replacement in math_symbols.items():
            latex = re.sub(pattern, replacement, latex)
        
        # Step 4: Fix table formatting issues
        latex = re.sub(r'\\begin\{tabular\}\{[^}]*\}', 
                      lambda m: m.group(0).replace('|', ''), latex)
        latex = re.sub(r'\\item\s*\\item', r'\\item', latex)
        
        # Step 5: Fix empty math delimiters
        latex = re.sub(r'\$\s*\$', '', latex)
        latex = re.sub(r'\$([^$]*)\$\$([^$]*)\$', r'$\1\2$', latex)
        
        # Step 6: Ensure proper spacing around math
        latex = re.sub(r'([^\\])\$', r'\1 $', latex)
        latex = re.sub(r'\$([^\\])', r'$ \1', latex)
        
        # Step 7: Remove any remaining problematic patterns
        latex = re.sub(r'\\diagramplaceholder\{[^}]*\}', '', latex)
        latex = re.sub(r'\\tableplaceholder\{[^}]*\}', '', latex)
        
        # Step 8: Clean up multiple backslashes
        latex = re.sub(r'\\\\+', r'\\\\', latex)
        
        logger.info("Enhanced LaTeX processing completed successfully")
        return latex
        
    except Exception as e:
        logger.error(f"Error in enhanced LaTeX processing: {e}")
        return latex

def generate_question_paper(
    grade: str,
    subject: str,
    total_marks: int,
    difficulty_split: dict,
    num_questions: int,
    board: str,
    blooms_levels: list,
    custom_instructions: str,
    syllabus_path: Optional[str] = None,
    sample_path: Optional[str] = None,
    include_images: bool = True,
    question_bank_path: Optional[str] = None,
    use_question_bank_only: bool = False,
    paper_template: str = "default",
    blueprint_path: Optional[str] = None
) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Main function to generate question paper with comprehensive error handling and image support."""
    logger.info(f"Starting question paper generation for {subject} (Grade {grade})")
    paper_text = ""
    try:
        # Determine the source of questions
        if use_question_bank_only:
            # Enhanced logic for using an existing question bank with AI selection
            if not question_bank_path or not os.path.exists(question_bank_path):
                return None, None, None, "Question bank file not found or path is invalid."
            logger.info(f"Loading questions from bank: {question_bank_path}")
            questions = load_question_bank(question_bank_path)
            if not questions:
                return None, None, None, "No questions found in the provided question bank file. Ensure questions are in column 'H' and options in column 'I'."
            if len(questions) < num_questions:
                return None, None, None, f"Not enough questions in the bank ({len(questions)}) to meet the requirement of {num_questions} questions."
            
            # Extract blueprint text if provided
            blueprint_text = None
            if blueprint_path and os.path.exists(blueprint_path):
                blueprint_text = extract_text_from_pdf(blueprint_path)
                logger.info("Paper blueprint loaded for AI question selection")
            
            # Use AI to intelligently select questions from the bank
            paper_text = select_questions_from_bank_with_ai(
                questions, num_questions, grade, subject, total_marks, 
                difficulty_split, board, blooms_levels, custom_instructions, 
                blueprint_text
            )
            syllabus_text = None
            sample_text = None
        else:
            # Logic for generating questions with AI
            logger.info("Generating questions using AI model.")
            syllabus_text = None
            if syllabus_path and os.path.exists(syllabus_path):
                syllabus_text = extract_text_from_pdf(syllabus_path)
            sample_text = None
            if sample_path and os.path.exists(sample_path):
                sample_text = extract_text_from_pdf(sample_path)

            paper_text = generate_questions_for_paper(
                grade, subject, total_marks, difficulty_split, num_questions, board,
                blooms_levels, custom_instructions, syllabus_text, sample_text
            )
    except Exception as e:
        logger.error(f"Error during question sourcing: {e}\n{traceback.format_exc()}")
        return None, None, None, f"An unexpected error occurred: {e}"

    if not paper_text or "Error" in paper_text:
        logger.error("Question generation failed or returned an error.")
        return None, None, None, paper_text or "Failed to generate question content."

    # --- LaTeX and Preview Generation ---
    try:
        # Format and post-process only the questions, not the preamble
        formatted_questions = format_questions(paper_text, include_images=include_images, subject=subject, grade=grade)
        # Enhanced LaTeX sanitization pipeline for foolproof compilation
        formatted_questions = re.sub(r'\\diagramplaceholder\{[^}]*\}', '', formatted_questions)
        formatted_questions = re.sub(r'\\tableplaceholder\{[^}]*\}', '', formatted_questions)
        
        # Step 1: Enhanced LaTeX processing (handles most issues)
        formatted_questions = enhanced_latex_processing(formatted_questions)
        
        # Step 2: Run specific cleaners for remaining issues
        formatted_questions = fix_invalid_siunitx_units(formatted_questions)
        formatted_questions = fix_split_latex_commands(formatted_questions)
        formatted_questions = fix_split_siunitx_macros(formatted_questions)
        formatted_questions = fix_siunitx_braces(formatted_questions)
        formatted_questions = clean_siunitx_units(formatted_questions)
        
        # Step 3: Final generic sanitizers
        formatted_questions = sanitize_latex_macros(formatted_questions)
        formatted_questions = escape_latex_special_chars(formatted_questions)
        formatted_questions = remove_double_backslashes_in_text(formatted_questions)
        date_str = datetime.today().strftime("%B %d, %Y")
        time_str = datetime.today().strftime("%I:%M %p")
        
        # Select template based on paper_template parameter
        if paper_template == "aus":
            tex_template = get_aus_paper_template(grade, subject, total_marks, date_str, time_str)
        elif paper_template == "aga":
            tex_template = get_aga_paper_template(grade, subject, total_marks, date_str, time_str)
        else:
            # Default template
            tex_template = f"""\\documentclass[12pt]{{article}}
{LATEX_PACKAGES}
{LATEX_HEADER}

\\begin{{document}}

\\begin{{center}}
    \\textbf{{ASHOKA GROUP OF SCHOOLS}} \\
    \\textbf{{ASHOKA UNIVERSAL SCHOOL}} \\
    \\textbf{{Academic Session 2025–2026}} \\
    \\textbf{{Assessment–I}} \\
    \\textbf{{Subject: {subject}}} \\
    \\textbf{{Grade: {grade}}}
\\end{{center}}
\\vspace{{1cm}}

\\begin{{multicols}}{{2}}
    \\begin{{flushleft}}
        \\textbf{{Date:}} {date_str}
    \\end{{flushleft}}
    \\begin{{flushright}}
        \\textbf{{Marks:}} {total_marks}\\\\
        \\textbf{{Time:}} {time_str}
    \\end{{flushright}}
\\end{{multicols}}

\\begin{{tcolorbox}}[colback=gray!5,colframe=black,title=\\textbf{{General Instructions}}]
\\begin{{itemize}}[leftmargin=*, nosep]
    \\item All questions are compulsory.
    \\item Marks for each question are indicated against it.
    \\item Answers should be brief and to the point.
    \\item For numerical problems, show all calculations.
    \\item Use of calculators is {'allowed' if int(grade) > 8 else 'not allowed'}.
    \\item Draw diagrams neatly where required.
    \\item Multiple choice questions must be answered by selecting the correct option.
\\end{{itemize}}
\\end{{tcolorbox}}

\\vspace{{1cm}}
\\begin{{enumerate}}[leftmargin=*, itemsep=1.2cm, topsep=0.5cm]
<<QUESTIONS>>
\\end{{enumerate}}

\\vfill
\\begin{{center}}
\\textit{{--- End of Question Paper ---}}
\\end{{center}}
\\end{{document}}
"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        tex_filename = f"Grade{grade}_{subject.replace(' ', '_')}_QP_{timestamp}.tex"
        tex_path = os.path.join(UPLOAD_DIR, tex_filename)
        pdf_path = tex_path.replace(".tex", ".pdf")
        with open(tex_path, "w", encoding="utf-8") as f:
            # Insert the sanitized questions into the template
            final_latex = tex_template.replace('<<QUESTIONS>>', formatted_questions)
            f.write(final_latex)
        logger.info(f"LaTeX file written: {tex_path}")
        # Compile LaTeX to PDF
        success, error_log = compile_latex_to_pdf(tex_path, pdf_path)
        # Always generate preview_html, even if LaTeX fails
        preview_html = generate_html_preview(grade, subject, total_marks, date_str, paper_text, include_images=include_images)
        if not success:
            return None, tex_path, preview_html, error_log or "LaTeX compilation failed"
        return pdf_path, tex_path, preview_html, None
    except Exception as e:
        logger.error(f"Error during LaTeX and preview generation: {e}\n{traceback.format_exc()}")
        return None, None, None, f"An unexpected error occurred during document generation: {e}"

def generate_html_preview(grade: str, subject: str, total_marks: int, date_str: str, paper_text: str, include_images: bool = True) -> str:
    """Generate a professional HTML preview of the question paper, optionally including images for diagrams."""
    logger.info("Generating HTML preview")
    questions = _parse_paper_text_to_questions(paper_text)
    questions_html = []
    
    for i, q in enumerate(questions, 1):
        metadata = extract_metadata(q)
        clean_q = metadata["clean_text"]
        marks = metadata["marks"]
        needs_diagram = metadata["needs_diagram"]
        needs_table = metadata["needs_table"]
        is_mcq = metadata["is_mcq"]
        blooms_level = metadata["blooms_level"]
        # Distinct question number and marks badge
        marks_html = f'<span class="question-marks-badge">{marks} marks</span>' if marks != "0" else ""
        # For MCQ, show only the stem as question text
        if is_mcq:
            parts = clean_q.split('\n')
            question_text = parts[0].strip()
        else:
            question_text = clean_q
        # Question header: number, text, marks
        question_header = f'<div class="question-header"><span class="question-number">{i}.</span> <span class="question-text-main">{question_text}</span> {marks_html}</div>'
        # MCQ options
        mcq_html = ""
        if is_mcq:
            options_html = '<div class="mcq-options">'
            option_pattern = re.compile(r'^\s*[\[\(]?([A-D])[\]\)\.]?\s*(.*)$')
            # Split the clean question text (which now contains all options) into lines
            parts = clean_q.split('\n')
            for part in parts[1:]: # Start from the second line for options
                match = option_pattern.match(part.strip())
                if match:
                    letter = match.group(1).upper()
                    text = match.group(2).strip()
                    # Add each option to the HTML list
                    options_html += f'<div class="mcq-option"><span class="option-letter">{letter}</span> {text}</div>'
            options_html += '</div>'
            mcq_html = options_html
        # Diagram
        diagram_html = ""
        if needs_diagram:
            if include_images:
                logger.info(f"[IMAGE] Generating diagram for preview question {i}: {clean_q[:50]}...")
                q_hash = hashlib.md5(clean_q.encode('utf-8')).hexdigest()[:10]
                image_filename = f"diagram_{q_hash}.png"
                image_path = os.path.join(UPLOAD_DIR, image_filename)
                default_prompt = get_strict_diagram_prompt(clean_q, subject=subject, grade=grade)
                
                if not os.path.exists(image_path):
                    try:
                        logger.info(f"[GEN] Generating diagram for preview question {i}...")
                        result = generate_diagram_image(default_prompt, output_filename=image_path)
                        if result and os.path.exists(image_path):
                            # Verify integrity
                            try:
                                with Image.open(image_path) as im:
                                    im.verify()
                                logger.info(f"[OK] Diagram generated and verified for preview question {i}: {image_filename}")
                            except Exception as verr:
                                logger.warning(f"[WARN] Generated diagram failed integrity check: {verr}")
                                try:
                                    os.remove(image_path)
                                except Exception:
                                    pass
                        else:
                            logger.error(f"[ERROR] Diagram generation failed for preview question {i}")
                    except Exception as e:
                        logger.error(f"[ERROR] Diagram generation error for preview question {i}: {e}")
                else:
                    logger.info(f"[INFO] Diagram already exists for preview question {i}: {image_filename}")
                
                rel_path = f"{UPLOAD_DIR}/{image_filename}"
                diagram_html = f'<div class="diagram-image-card"><img src="/{rel_path}" alt="Diagram for question {i}" class="diagram-img"/>'
                diagram_html += '<div class="diagram-note">No text or labels should appear in the diagram except for essential indicators (A, B, 1, 2, etc.), mathematical symbols, or blank lines.</div></div>'
            else:
                logger.info(f"[INFO] Preview question {i} needs diagram but image generation is disabled")
            diagram_html = """
            <div class="diagram-placeholder">
                <i class="fas fa-image"></i> Diagram: Content would appear here
            </div>
            """
        else:
            logger.debug(f"[DEBUG] Preview question {i} does not require diagram")
        # Table placeholder (if needed)
        table_html = ""
        if needs_table:
            table_html = """
            <div class="table-placeholder">
                <i class="fas fa-table"></i> Table: Content would appear here
            </div>
            """
        # Bloom's level
        blooms_html = f'<div class="blooms-level"><strong>Bloom\'s:</strong> {blooms_level}</div>' if blooms_level else ""
        # Compose question card
        question_html = f"""
        <div class="question-card">
            {question_header}
            {diagram_html}
            {mcq_html}
            {table_html}
            {blooms_html}
        </div>
        """
        questions_html.append(question_html)
    # MathJax config for mhchem and siunitx
    mathjax_config = '''<script type="text/x-mathjax-config">
    MathJax = {
      tex: {
        packages: {'[+]': ['mhchem', 'siunitx']},
        inlineMath: [['$', '$'], ['\\(', '\\)']],
        displayMath: [['$$', '$$'], ['\\[', '\\]']],
        processEscapes: true
      },
      options: {
        ignoreHtmlClass: 'tex2jax_ignore',
        processHtmlClass: 'tex2jax_process'
      },
      loader: {load: ['[tex]/mhchem', '[tex]/siunitx']}
    };
    </script>'''
    return f"""
<!DOCTYPE html>
<html lang=\"en\">
<head>
    <meta charset=\"UTF-8\">
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">
    <title>{grade} {subject} Question Paper Preview</title>
    <link href=\"https://fonts.googleapis.com/css2?family=Roboto:wght@300;400;500;700&family=Playfair+Display:wght@700&display=swap\" rel=\"stylesheet\">
    <link rel=\"stylesheet\" href=\"https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css\">
    <script src=\"https://polyfill.io/v3/polyfill.min.js?features=es6\"></script>
    {mathjax_config}
    <script id=\"MathJax-script\" async src=\"https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js\"></script>
    <style>
        body {{
            font-family: 'Roboto', sans-serif;
            background: linear-gradient(120deg, #f5f7fa 0%, #e3e9f0 100%);
            min-height: 100vh;
            margin: 0;
        }}
        .container {{
            max-width: 900px;
            margin: 40px auto 0 auto;
            padding: 24px 18px 40px 18px;
            background-color: #fff;
            border-radius: 12px;
            box-shadow: 0 8px 32px rgba(44,62,80,0.10);
        }}
        .header {{
            background: linear-gradient(135deg, #2c3e50, #3498db);
            color: white;
            padding: 30px 0 18px 0;
            margin-bottom: 32px;
            text-align: center;
            border-radius: 8px 8px 0 0;
            position: relative;
        }}
        .header h1 {{
            font-family: 'Playfair Display', serif;
            font-size: 2.3rem;
            margin-bottom: 6px;
        }}
        .header .subtitle {{
            font-size: 1.15rem;
            opacity: 0.93;
        }}
        .header .date {{
            font-size: 1rem;
            margin-top: 10px;
            opacity: 0.8;
        }}
        .instructions {{
            background-color: #f8f9fa;
            border-left: 4px solid #3498db;
            padding: 20px 24px;
            margin-bottom: 32px;
            border-radius: 4px;
        }}
        .instructions h2 {{
            color: #2c3e50;
            margin-bottom: 10px;
            font-size: 1.15rem;
        }}
        .instructions ul {{
            padding-left: 20px;
        }}
        .instructions li {{
            margin-bottom: 5px;
        }}
        .question-container {{
            margin-bottom: 40px;
        }}
        .question-container h2 {{
            color: #2c3e50;
            border-bottom: 2px solid #3498db;
            padding-bottom: 5px;
            margin-bottom: 20px;
            font-size: 1.3rem;
        }}
        .question-card {{
            background: #fafdff;
            border: 1.5px solid #e3e9f0;
            border-radius: 10px;
            box-shadow: 0 2px 8px rgba(44,62,80,0.06);
            margin-bottom: 28px;
            padding: 22px 20px 18px 20px;
            transition: box-shadow 0.2s, border 0.2s;
            position: relative;
        }}
        .question-card:hover {{
            box-shadow: 0 6px 24px rgba(44,62,80,0.13);
            border: 1.5px solid #b0b8c1;
        }}
        .question-header {{
            display: flex;
            align-items: center;
            margin-bottom: 12px;
        }}
        .question-number {{
            background: #3498db;
            color: #fff;
            border-radius: 50%;
            width: 32px;
            height: 32px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            font-size: 1.1rem;
            margin-right: 16px;
            box-shadow: 0 2px 6px rgba(44,62,80,0.10);
        }}
        .question-text-main {{
            font-size: 1.08rem;
            font-weight: 500;
            color: #2c3e50;
            flex: 1;
        }}
        .question-marks-badge {{
            background: #2c3e50;
            color: #fff;
            border-radius: 16px;
            padding: 4px 14px;
            font-size: 0.98rem;
            font-weight: 500;
            margin-left: 18px;
            box-shadow: 0 1px 4px rgba(44,62,80,0.08);
        }}
        .diagram-image-card {{
            margin: 18px 0 10px 0;
            padding: 14px 10px 10px 10px;
            background: #f8f9fa;
            border: 2px solid #dee2e6;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(44,62,80,0.07);
            text-align: center;
        }}
        .diagram-img {{
            max-width: 80%;
            height: auto;
            display: block;
            margin: 0 auto 10px auto;
            border-radius: 6px;
            border: 1.5px solid #b0b8c1;
            box-shadow: 0 1px 4px rgba(44,62,80,0.10);
        }}
        .diagram-note {{
            font-size: 0.95em;
            color: #6c757d;
            margin-top: 8px;
        }}
        .mcq-options {{
            margin: 15px 0 0 30px;
        }}
        .mcq-option {{
            margin-bottom: 8px;
            padding-left: 10px;
            border-left: 2px solid #dee2e6;
        }}
        .option-letter {{
            font-weight: bold;
            margin-right: 10px;
            color: #2c3e50;
        }}
        .blooms-level {{
            margin-top: 10px;
            font-size: 0.97rem;
            color: #6c757d;
            font-style: italic;
        }}
        .footer {{
            text-align: center;
            margin-top: 50px;
            padding: 20px;
            color: #6c757d;
            font-size: 0.97rem;
            border-top: 1px solid #dee2e6;
            }}
        @media (max-width: 768px) {{
            .container {{
                padding: 10px;
            }}
            .header h1 {{
                font-size: 1.5rem;
            }}
            .question-card {{
                padding: 14px 8px 12px 8px;
            }}
            .question-header {{
                flex-direction: column;
                align-items: flex-start;
            }}
            .question-number {{
                margin-bottom: 6px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{subject}</h1>
            <div class="subtitle">Grade {grade} Question Paper</div>
            <div class="date">{date_str} • {total_marks} Marks</div>
        </div>
        <div class="instructions">
            <h2>General Instructions</h2>
            <ul>
                <li>All questions are compulsory</li>
                <li>Marks for each question are indicated against it</li>
                <li>Answers should be brief and to the point</li>
                <li>For numerical problems, show all calculations</li>
                <li>Draw diagrams neatly where required</li>
                <li>Multiple choice questions must be answered by selecting the correct option</li>
            </ul>
        </div>
        <div class="question-container">
            <h2>Questions</h2>
            {"".join(questions_html)}
        </div>
        <div class="footer">
            <p>Generated using Academic Question Paper Generator • Confidential until exam day</p>
        </div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""

def generate_table_latex_from_question(question_text: str, table_data: str = "") -> str:
    """
    Generate a LaTeX tabular environment from table_data.
    Accepts either markdown-style tables or whitespace-separated values.
    """
    # Try to parse markdown table
    lines = [line.strip() for line in table_data.split('\n') if line.strip()]
    if not lines:
        # Fallback: dummy table
        return r"""
\begin{center}
\begin{tabular}{|c|c|c|}
\hline
Column 1 & Column 2 & Column 3 \\
\hline
Data 1 & Data 2 & Data 3 \\
\hline
\end{tabular}
\end{center}
"""
    # Remove markdown header separator if present
    if len(lines) > 1 and re.match(r'^\s*\|?\s*-+\s*\|', lines[1]):
        lines.pop(1)
    # Parse rows
    rows = []
    for line in lines:
        # Remove leading/trailing pipes and split by pipe or whitespace
        if "|" in line:
            cells = [cell.strip() for cell in line.strip("|").split("|")]
        else:
            cells = [cell.strip() for cell in line.split()]
        rows.append(cells)
    # Determine column count
    ncols = max(len(row) for row in rows)
    # Build LaTeX table
    latex = [r"\begin{center}", rf"\begin{{tabular}}{{|{'c|'*ncols}}}", r"\hline"]
    for row in rows:
        latex.append(" & ".join(row + [""] * (ncols - len(row))) + r" \\ \hline")
    latex.append(r"\end{tabular}")
    latex.append(r"\end{center}")
    return "\n".join(latex)

# Add a function to load and sample questions from an uploaded question bank (Excel/CSV)
def load_question_bank(filepath: str) -> List[str]:
    """
    Load questions from an Excel or CSV file.
    It reads 'Question' from column H, 'Options' from column I, and 'Marks' from column G.
    It robustly handles cases where the first MCQ option is attached to the question stem.
    """
    questions = []
    try:
        df = pd.read_excel(filepath) if filepath.endswith('.xlsx') else pd.read_csv(filepath)
        
        # Dynamically find column names or fall back to indices
        column_map = {
            'question': 'Question',
            'options': 'Options',
            'marks': 'Marks'
        }
        
        # Find actual column names in the dataframe, case-insensitive
        for key, default_name in column_map.items():
            found = False
            for col in df.columns:
                if default_name.lower() == col.lower():
                    column_map[key] = col
                    found = True
                    break
            if not found:
                # If a standard name isn't found, fallback to index
                if key == 'question': column_map[key] = df.columns[7] # H
                elif key == 'options': column_map[key] = df.columns[8] # I
                elif key == 'marks': column_map[key] = df.columns[6]   # G

        for index, row in df.iterrows():
            question_text = str(row.get(column_map['question'], '')).strip()
            options_text = str(row.get(column_map['options'], '')).strip()
            marks = row.get(column_map['marks'], 1)

            try:
                marks = int(marks) if pd.notna(marks) else 1
            except (ValueError, TypeError):
                marks = 1

            if not question_text:
                continue

            # Robustly find and detach the first MCQ option if it's attached to the question
            match = re.search(r'(?<!^)\s*([\[\(]?[A-Da-d][\]\)\.])', question_text)
            if match:
                split_index = match.start()
                first_option_part = question_text[split_index:].strip()
                question_text = question_text[:split_index].strip()
                options_text = f"{first_option_part} {options_text}".strip()

            # Format the question based on whether it has options
            if options_text:
                # This is an MCQ. Add metadata and format the options.
                final_question_str = f"[MULTIPLE CHOICE] {question_text} [{marks}]\n"
                
                # Split the full options string right before each option marker (e.g., "A)", "B)")
                option_lines = re.split(r'\s*(?=[\[\(]?[A-Da-d][\]\)\.])', options_text)
                
                for line in option_lines:
                    if line.strip():
                        final_question_str += f"{line.strip()}\n"
                
                questions.append(final_question_str.strip())
            else:
                # This is a regular (non-MCQ) question.
                questions.append(f"{question_text} [{marks}]")
                
    except Exception as e:
        logger.error(f"Error loading question bank from {filepath}: {e}\n{traceback.format_exc()}")
        return []
        
    return questions
def get_aus_paper_template(grade: str, subject: str, total_marks: int, date_str: str, time_str: str) -> str:
    """Return AUS exam paper template with proper formatting."""
    return f"""\\documentclass[12pt, a4paper]{{exam}}
% Essential packages for PDFLaTeX compatibility
\\usepackage[utf8]{{inputenc}}
\\usepackage[T1]{{fontenc}}
\\usepackage{{lmodern}}
\\usepackage{{textcomp}}
\\usepackage{{gensymb}}
\\usepackage{{amsmath}}
\\usepackage{{amssymb}}
\\usepackage{{amsfonts}}
\\usepackage{{amsthm}}
\\usepackage{{mathrsfs}}
\\usepackage{{geometry}}
\\usepackage{{graphicx}}
\\usepackage{{tikz}}
\\usepackage{{pgfplots}}
\\pgfplotsset{{compat=1.15}}
\\usepackage{{enumitem}}
\\usepackage{{tabularx}}
\\usepackage{{booktabs}}
\\usepackage{{array}}
\\usepackage{{float}}
\\usepackage{{wrapfig}}
\\usepackage{{multicol}}
\\usepackage{{multirow}}
\\usepackage{{longtable}}
\\usepackage{{xcolor}}
\\usepackage{{setspace}}
\\usepackage{{titlesec}}
\\usepackage{{lastpage}}
\\usepackage{{fancyhdr}}
\\usepackage{{caption}}
\\usepackage{{subcaption}}
\\usepackage{{tcolorbox}}
\\usepackage[version=4]{{mhchem}}
\\usepackage{{chemformula}}
\\usepackage{{siunitx}}
\\usepackage{{hyperref}}
\\usetikzlibrary{{shadows,patterns,shapes.geometric,calc,positioning,arrows.meta}}

% PAGE GEOMETRY & SPACING
\\geometry{{a4paper, margin=1.5cm, top=2cm, bottom=2cm, headheight=15pt}}
\\setlength{{\\parindent}}{{0pt}}
\\setlength{{\\parskip}}{{0.5em}}
\\renewcommand{{\\baselinestretch}}{{1.1}}

% CUSTOM COLORS
\\definecolor{{ashokablue}}{{RGB}}{{0, 82, 155}}
\\definecolor{{ashokagold}}{{RGB}}{{255, 204, 0}}
\\definecolor{{lightblue}}{{RGB}}{{240, 248, 255}}

% HEADER & FOOTER
\\pagestyle{{headandfoot}}
\\firstpageheader{{}} {{}} {{\\textbf{{Document No. ACA/R/08 Rev. 00 Date : 02.02.2022}}}}
\\runningheader{{}} {{}} {{}}
\\firstpagefooter{{2025-26/Assessment I/Grade {grade}/{subject}}} {{}} {{\\textbf{{Page \\thepage\\ of \\pageref{{LastPage}}}}}}
\\runningfooter{{2025-26/Assessment I/Grade {grade}/{subject}}} {{}} {{\\textbf{{Page \\thepage\\ of \\pageref{{LastPage}}}}}}

% Section formatting
\\titleformat{{\\section}}{{\\normalfont\\Large\\bfseries}}{{\\thesection}}{{1em}}{{}}
\\titlespacing{{\\section}}{{0pt}}{{12pt}}{{6pt}}

% Question formatting
\\renewcommand{{\\questionshook}}{{\\setlength{{\\itemsep}}{{12pt}}}}
\\renewcommand{{\\partshook}}{{\\setlength{{\\itemsep}}{{8pt}}}}

\\begin{{document}}

% LOGO & HEADER
\\begin{{center}}
\\textbf{{\\textcolor{{ashokablue}}{{ASHOKA GROUP OF SCHOOLS}}}}\\\\
\\vspace{{0.2cm}}
\\textbf{{ACADEMIC SESSION 2025–2026}}\\\\
\\vspace{{0.3cm}}
\\textbf{{ASSESSMENT 1}}\\\\
\\vspace{{0.3cm}}
\\textbf{{GRADE {grade.upper()}}}\\\\
\\vspace{{0.3cm}}
\\textbf{{Maximum Marks: {total_marks} \\hfill {subject.upper()} \\hfill \\hspace{{1cm}} Time: 2 Hours }}\\\\
\\vspace{{0.5cm}}

% Instructions box
\\tikzstyle{{mybox}} = [draw=ashokablue, fill=lightblue, very thick, rectangle, rounded corners, inner sep=10pt, inner ysep=10pt]
\\begin{{tikzpicture}}
\\node [mybox] {{
\\begin{{minipage}}{{0.95\\textwidth}}
\\begin{{center}}
\\textbf{{\\color{{ashokablue}}INSTRUCTIONS}}
\\end{{center}}
\\begin{{itemize}}[leftmargin=*]
\\item Answer to this paper must be written on the paper provided separately.
\\item You will not be allowed to write during the first 15 minutes. This time is to be spent in reading the question paper.
\\item The time given at the head of this paper is the time allowed for writing the answers.
\\item Attempt all questions from \\textbf{{Section I}} and any \\textbf{{four}} questions from \\textbf{{Section II}}.
\\item The intended marks for questions or parts of questions are given in brackets [ ].
\\item All working, including rough work, should be done on the same sheet as the rest of the answer.
\\item Draw neat diagrams wherever necessary.
\\end{{itemize}}
\\end{{minipage}}
}};
\\end{{tikzpicture}}
\\end{{center}}

\\begin{{center}}
\\textbf{{\\color{{black}} SECTION I ({int(total_marks * 0.5)} Marks) \\\\ (Attempt all questions)}}
\\end{{center}}

\\begin{{questions}}
<<QUESTIONS>>
\\end{{questions}}

\\begin{{center}}
\\textbf{{\\Large }}
\\end{{center}}

\\end{{document}}
"""

def get_aga_paper_template(grade: str, subject: str, total_marks: int, date_str: str, time_str: str) -> str:
    """Return AGA exam paper template with proper formatting."""
    return f"""\\documentclass[11pt]{{exam}}
% Essential packages for PDFLaTeX compatibility
\\usepackage[utf8]{{inputenc}}
\\usepackage[T1]{{fontenc}}
\\usepackage{{lmodern}}
\\usepackage{{textcomp}}
\\usepackage{{gensymb}}
\\usepackage{{amsmath}}
\\usepackage{{amssymb}}
\\usepackage{{amsfonts}}
\\usepackage{{amsthm}}
\\usepackage{{mathrsfs}}
\\usepackage{{geometry}}
\\usepackage{{graphicx}}
\\usepackage{{tikz}}
\\usepackage{{pgfplots}}
\\pgfplotsset{{compat=1.15}}
\\usepackage{{enumitem}}
\\usepackage{{lastpage}}
\\usepackage{{fancyhdr}}
\\usepackage{{booktabs}}
\\usepackage{{array}}
\\usepackage{{tabularx}}
\\usepackage{{multirow}}
\\usepackage{{multicol}}
\\usepackage{{longtable}}
\\usepackage{{float}}
\\usepackage{{wrapfig}}
\\usepackage{{caption}}
\\usepackage{{subcaption}}
\\usepackage{{xcolor}}
\\usepackage{{setspace}}
\\usepackage{{tcolorbox}}
\\usepackage[version=4]{{mhchem}}
\\usepackage{{chemformula}}
\\usepackage{{siunitx}}
\\usepackage{{hyperref}}
\\usetikzlibrary{{shapes, shadows, arrows.meta, positioning, patterns, angles, quotes, calc}}

\\geometry{{a4paper, margin=1in}}

% HEADER & FOOTER
\\pagestyle{{fancy}}
\\fancyhf{{}} % Clear all header and footer fields
\\fancyhead[R]{{\\textsc{{AGA Term1//2025-2026/Grade-{grade}/{subject}/Paper1}}}}
\\fancyfoot[C]{{Page \\thepage\\ of \\pageref{{LastPage}}}}
\\fancyfoot[R]{{\\textsc{{Page Total - {total_marks}}}}}
\\renewcommand{{\\headrulewidth}}{{1pt}}
\\renewcommand{{\\footrulewidth}}{{1pt}}

\\pointpoints{{mark}}{{marks}}
\\boxedpoints
\\pointsdroppedatright
\\marginpointname{{ \\points}}

\\begin{{document}}

\\begin{{center}}
\\textbf{{\\Large AGA EXAMINATION}}\\\\
\\vspace{{0.3cm}}
\\textbf{{Grade {grade} - {subject}}}\\\\
\\vspace{{0.2cm}}
\\textbf{{Date: {date_str} \\hfill Time: {time_str}}}\\\\
\\vspace{{0.2cm}}
\\textbf{{Total Marks: {total_marks}}}\\\\
\\vspace{{0.5cm}}
\\end{{center}}

\\begin{{tcolorbox}}[colback=gray!10,colframe=black,title=\\textbf{{Instructions}}]
\\begin{{itemize}}[leftmargin=*, nosep]
\\item Read all questions carefully before answering.
\\item Answer all questions in the spaces provided.
\\item Show all working for numerical problems.
\\item Use appropriate units where required.
\\item Marks are indicated in brackets for each question.
\\end{{itemize}}
\\end{{tcolorbox}}

\\vspace{{1cm}}

\\begin{{questions}}
<<QUESTIONS>>
\\end{{questions}}

\\newpage
\\begin{{center}}
\\textbf{{BLANK PAGE}}
\\end{{center}}

\\end{{document}}
"""
def select_questions_from_bank_with_ai(
    questions: List[str], 
    num_questions: int, 
    grade: str, 
    subject: str, 
    total_marks: int,
    difficulty_split: dict, 
    board: str, 
    blooms_levels: list, 
    custom_instructions: str,
    blueprint_text: Optional[str] = None
) -> str:
    """
    Use AI to intelligently select questions from a question bank based on paper requirements.
    """
    logger.info(f"Using AI to select {num_questions} questions from bank of {len(questions)} questions")
    
    try:
        # Prepare the question bank text
        questions_text = "\n\n".join([f"Question {i+1}: {q}" for i, q in enumerate(questions)])
        
        # Build the AI prompt for intelligent question selection
        prompt = f"""You are an expert educator tasked with selecting the most appropriate questions from a question bank to create a well-balanced exam paper.

**Paper Requirements:**
- Grade: {grade}
- Subject: {subject}
- Board: {board}
- Total Marks: {total_marks}
- Number of Questions: {num_questions}
- Difficulty Distribution: Easy: {difficulty_split.get('easy', 0)}%, Medium: {difficulty_split.get('medium', 0)}%, Hard: {difficulty_split.get('hard', 0)}%
- Bloom's Taxonomy Levels: {', '.join(blooms_levels) if blooms_levels else 'Not specified'}

**Custom Instructions:**
{custom_instructions if custom_instructions else 'None provided'}

**Paper Blueprint/Structure:**
{blueprint_text if blueprint_text else 'No specific blueprint provided - use standard academic paper structure'}

**Available Question Bank:**
{questions_text}

**Task:**
Select exactly {num_questions} questions from the above question bank that best match the paper requirements. Consider:

1. **Difficulty Balance**: Ensure the selected questions match the specified difficulty distribution
2. **Content Coverage**: Select questions that cover different topics/concepts appropriately
3. **Question Types**: Include a good mix of question types (MCQ, short answer, long answer, etc.)
4. **Bloom's Taxonomy**: If specified, ensure questions align with the cognitive levels
5. **Blueprint Alignment**: If a blueprint is provided, follow its structure and requirements
6. **Mark Distribution**: Ensure the total marks align with the paper requirements

**Output Format:**
Return only the selected questions in their original format, numbered sequentially from 1 to {num_questions}. Do not add any additional commentary or explanations.

**Selected Questions:**"""

        # Generate response using Gemini
        if GENAI_AVAILABLE:
            if hasattr(genai, 'GenerativeModel'):
                model = genai.GenerativeModel(GEMINI_MODEL)
                response = model.generate_content(prompt)
                selected_questions = response.text
            else:
                # Fallback for older API
                response = client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=[{"parts": [{"text": prompt}]}]
                )
                selected_questions = response.candidates[0].content.parts[0].text
        else:
            logger.error("Gemini API not available")
            # Fallback to random selection
            import random
            selected = random.sample(questions, min(num_questions, len(questions)))
            selected_questions = '\n\n'.join([f"Question {i+1}: {q}" for i, q in enumerate(selected)])

        logger.info("AI question selection completed successfully")
        return selected_questions

    except Exception as e:
        logger.error(f"Error in AI question selection: {e}")
        # Fallback to random selection
        import random
        selected = random.sample(questions, min(num_questions, len(questions)))
        selected_questions = '\n\n'.join([f"Question {i+1}: {q}" for i, q in enumerate(selected)])
        logger.info("Fell back to random question selection")
        return selected_questions