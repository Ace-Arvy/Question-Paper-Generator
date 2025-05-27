import os
import re
import pandas as pd
import google.generativeai as genai
from dotenv import load_dotenv
import fitz  # PyMuPDF
import pytesseract
from PIL import Image as PILImage
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

# Load environment variables and configure the generative AI model
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

TOKEN_LIMIT = 10000  # Max tokens to process from input file

# Superscript mapping
SUPERSCRIPTS = str.maketrans("0123456789+-=()", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾")

def latex_to_readable_unicode(expr):
    """
    Simplify basic LaTeX math to Unicode-readable format for Excel display.
    """
    try:
        expr = re.sub(r"\^{\s*([^\}]+)\s*}", lambda m: str(m.group(1)).translate(SUPERSCRIPTS), expr)
        expr = re.sub(r"\^([0-9])", lambda m: m.group(1).translate(SUPERSCRIPTS), expr)
        expr = re.sub(r"\\frac\s*{([^}]+)}{([^}]+)}", r"(\1)/(\2)", expr)
        expr = re.sub(r"\\sqrt\s*{([^}]+)}", r"√(\1)", expr)
        expr = expr.replace(r"\cdot", "·").replace(r"\times", "×").replace(r"\div", "÷")
        return expr
    except Exception as e:
        print(f"Error converting LaTeX: {e}")
        return expr

def extract_text_from_file(file_path):
    """
    Extract text from a file. Supports both PDF and plain text files.
    For PDFs, uses PyMuPDF for text extraction and Tesseract OCR as a fallback.
    """
    try:
        if file_path.endswith(".pdf"):
            doc = fitz.open(file_path)
            text = "".join(page.get_text() for page in doc)

            # Use Tesseract OCR if PyMuPDF extraction is insufficient
            if len(text.strip()) < 100:
                text = ""
                for page in doc:
                    pix = page.get_pixmap()
                    img = PILImage.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    img = img.convert("L")  # Convert to grayscale
                    text += pytesseract.image_to_string(img, lang="eng", config="--psm 6")
        elif file_path.endswith(".txt"):
            with open(file_path, "r", encoding="utf-8") as file:
                text = file.read()
        else:
            raise ValueError("Unsupported file format. Only PDF and TXT files are supported.")
        
        # Limit text to TOKEN_LIMIT tokens
        tokens = text.split()
        if len(tokens) > TOKEN_LIMIT:
            text = " ".join(tokens[:TOKEN_LIMIT])
            print(f"Text truncated to {TOKEN_LIMIT} tokens.")
        return text
    except Exception as e:
        return f"Error extracting text: {e}"

def convert_latex_to_unicode(latex_code):
    """
    Wrapper to convert LaTeX to readable Unicode.
    """
    return latex_to_readable_unicode(latex_code)

def save_to_excel_with_unicode(data, excel_path):
    """
    Save the question bank to an Excel file with math-friendly formatting.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Question Bank"

    headers = ["Grade", "Subject", "Topic", "Question Type", "Difficulty", "Marks", "Question", "Options"]
    ws.append(headers)

    # Style headers
    header_font = Font(bold=True)
    for col in ws.iter_cols(min_row=1, max_row=1, min_col=1, max_col=len(headers)):
        for cell in col:
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_idx, row in enumerate(data, start=2):
        for col_idx, value in enumerate(row, start=1):
            if col_idx in [7, 8] and "$" in value:
                unicode_value = convert_latex_to_unicode(value)
                ws.cell(row=row_idx, column=col_idx, value=unicode_value)
            else:
                ws.cell(row=row_idx, column=col_idx, value=value)

    # Adjust column widths
    for col in ws.columns:
        max_length = max(len(str(cell.value)) if cell.value else 0 for cell in col)
        ws.column_dimensions[col[0].column_letter].width = max_length + 2

    os.makedirs(os.path.dirname(excel_path), exist_ok=True)
    wb.save(excel_path)
    print(f"Excel saved to {excel_path}")

def generate_questions(grade, subject, topic, question_type, difficulty, marks, num_questions, syllabus_text=None):
    """
    Generate questions using the Gemini model.
    """
    prompt = f"""Generate exactly {num_questions} {difficulty}-level {question_type} questions for Cambridge IGCSE {grade} grade {subject} on the topic of {topic}. Use Bloom's taxonomy.
Each question must be worth {marks} marks. Geneate questions that invoke critical thinking and problem-solving skills. Higher order thinking questions are preferred.
Ensure that the questions are relevant to the syllabus and curriculum.
Format:
- Question: The question text.
- Options: A, B, C, D (only if question type is MCQ).
Use LaTeX formatting for math.
Avoid any extra explanations or headers."""

    if syllabus_text:
        prompt += f"\nRefer to this syllabus: {syllabus_text}"

    model = genai.GenerativeModel('gemini-2.0-flash')
    response = model.generate_content(prompt)

    questions, options = [], []
    for line in response.text.split("\n"):
        if line.startswith("- Question:"):
            questions.append(line.replace("- Question:", "").strip())
            options.append("")
        elif line.startswith("- Options:") and question_type.lower() == "mcq":
            options[-1] = line.replace("- Options:", "").strip()
    return questions, options

def generate_question_bank(grade, subject, topic, question_type, difficulty, marks, num_questions, syllabus_path=None):
    """
    Generate question bank Excel file.
    """
    # Extract text from the uploaded file
    syllabus_text = extract_text_from_file(syllabus_path) if syllabus_path else None

    # Check if text was successfully extracted
    if not syllabus_text or syllabus_text.startswith("Error"):
        print("No valid text was extracted from the uploaded file.")
        return "Error: Unable to extract text from the uploaded file."

    # Generate questions and options
    questions, options = generate_questions(grade, subject, topic, question_type, difficulty, marks, num_questions, syllabus_text)

    # Prepare data for Excel
    data = []
    for i in range(len(questions)):
        row = [
            grade,
            subject,
            topic,
            question_type,
            difficulty,
            marks,
            questions[i],
            options[i] if question_type.lower() == "mcq" else ""
        ]
        data.append(row)

    # Save to Excel
    excel_path = f"uploads/Grade{grade}_{subject}_question_bank.xlsx"
    save_to_excel_with_unicode(data, excel_path)
    return excel_path
