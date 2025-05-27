import os
import subprocess
import fitz  # PyMuPDF
import pytesseract
from PIL import Image
from dotenv import load_dotenv
from datetime import datetime
import google.generativeai as genai
import re

# Load API keys
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Enhanced LaTeX template configuration
LATEX_PACKAGES = r"""
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{graphicx}
\usepackage{geometry}
\usepackage{enumitem}
\usepackage{xcolor}
\usepackage{booktabs}
\usepackage{array}
\usepackage{multirow}
\usepackage{float}
\usepackage{longtable}
\usepackage{hyperref}
\usepackage{siunitx}
\usepackage{chemformula}
\usepackage{physics}
\usepackage{mathrsfs}
\usepackage{lmodern}
\usepackage{titlesec}
\usepackage{fancyhdr}
\usepackage{lastpage}
\usepackage[version=4]{mhchem}
\usepackage{textcomp}
\usepackage{gensymb}
"""

LATEX_HEADER = r"""
\geometry{a4paper, margin=1in, headheight=15pt}
\setlength{\parindent}{0pt}
\pagestyle{fancy}
\fancyhf{}
\rhead{\thepage\ of \pageref{LastPage}}
\lhead{\textsc{Confidential Until Exam Day}}

% Custom symbols
\newcommand{\rupee}{\text{\textdollar}}
\newcommand{\degreeC}{\degree C}

% SI unit configuration
\sisetup{
    per-mode = symbol,
    fraction-function = \sfrac,
    inter-unit-product = \ensuremath{{}\cdot{}}
}
"""

def extract_text_from_pdf(path):
    try:
        doc = fitz.open(path)
        text = "".join(page.get_text() for page in doc)
        if len(text.strip()) < 100:
            text = ""
            for page in doc:
                pix = page.get_pixmap()
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                text += pytesseract.image_to_string(img)
        return text
    except Exception as e:
        return f"Error reading PDF: {e}"

def replace_unicode_characters(text):
    replacements = {
        '₹': r'\rupee',
        '≤': r'\leq',
        '≥': r'\geq',
        '⁻': r'^{-}',
        '¹': r'^{1}',
        '²': r'^{2}',
        '³': r'^{3}',
        'π': r'\pi',
        '°': r'\degree',
        '∠': r'\angle',
        '∪': r'\cup',
        '∩': r'\cap',
        'θ': r'\theta',
        '√': r'\sqrt{}',
        '%': r'\%',
        '×': r'\times',
        '÷': r'\div',
        '±': r'\pm',
        '≈': r'\approx',
        '≠': r'\neq',
        '∞': r'\infty',
        '∂': r'\partial',
        '∇': r'\nabla',
        '∴': r'\therefore',
        '∵': r'\because',
        '→': r'\rightarrow',
        '←': r'\leftarrow',
        '↔': r'\leftrightarrow',
        '⇒': r'\Rightarrow',
        '⇐': r'\Leftarrow',
        '⇔': r'\Leftrightarrow',
        'α': r'\alpha',
        'β': r'\beta',
        'γ': r'\gamma',
        'δ': r'\delta',
        'ε': r'\epsilon',
        'λ': r'\lambda',
        'μ': r'\mu',
        'σ': r'\sigma',
        'ω': r'\omega',
        'Ω': r'\ohm',
        'Δ': r'\Delta',
        'Σ': r'\Sigma',
        '∫': r'\int',
        '∬': r'\iint',
        '∭': r'\iiint',
        '∮': r'\oint',
    }
    for u_char, latex_cmd in replacements.items():
        text = text.replace(u_char, latex_cmd)
    return text

def escape_latex_text(text):
    special_chars = {
        '&': r'\&',
        '%': r'\%',
        '$': r'\$',
        '#': r'\#',
        '_': r'\_',
        '{': r'\{',
        '}': r'\}',
        '~': r'\textasciitilde{}',
        '^': r'\^{}',
        '\\': r'\textbackslash{}',
        '<': r'\textless{}',
        '>': r'\textgreater{}',
        '|': r'\textbar{}'
    }
    for char, esc in special_chars.items():
        text = text.replace(char, esc)
    return text

def extract_marks(question):
    """Extract marks from question text and clean it"""
    marks_match = re.search(r'\[(\d+)\]', question)
    if marks_match:
        marks = marks_match.group(1)
        clean_question = re.sub(r'\s*\[\d+\]\s*', '', question).strip()
        return clean_question, marks
    return question, "0"

def generate_table_latex_from_question(question):
    prompt = f"""
Analyze this question and generate ONLY a contextually relevant table in LaTeX format if absolutely necessary:
\"\"\"{question}\"\"\"

If the question clearly requires a table (contains words like 'table', 'tabular data', 'chart', or shows clear tabular information), 
generate a professional LaTeX table with appropriate columns and realistic sample data that matches the question context.

If no table is required, respond with exactly: 'NO TABLE REQUIRED'

Required format (if table is needed):
\\begin{{table}}[H]
\\centering
\\caption{{Relevant Caption}}
\\begin{{tabular}}{{|l|c|r|}} 
\\toprule
\\textbf{{Column 1}} & \\textbf{{Column 2}} & \\textbf{{Column 3}} \\\\ 
\\midrule
Data 1 & Data 2 & Data 3 \\\\ 
\\bottomrule
\\end{{tabular}}
\\label{{tab:example}}
\\end{{table}}

Key requirements:
1. Only generate tables when explicitly needed
2. Use realistic data that matches the question context
3. Include proper column headers
4. Keep table size appropriate (3-5 rows max)
5. Use booktabs style (\\toprule, \\midrule, \\bottomrule)
6. No explanations or additional text
7. Include caption and label
"""
    model = genai.GenerativeModel("gemini-2.0-flash")
    try:
        response = model.generate_content(prompt)
        text = response.text.strip()
        if "NO TABLE REQUIRED" in text.upper() or not text.strip():
            return None
        # Validate LaTeX table syntax
        if "\\begin{tabular}" in text and "\\end{tabular}" in text:
            # Ensure it uses booktabs rules
            text = text.replace("\\hline", "\\toprule").replace("\\hline", "\\midrule").replace("\\hline", "\\bottomrule")
            return text
        return None
    except Exception as e:
        print(f"Table generation error: {e}")
        return None

def process_question(q):
    """Process individual question with proper LaTeX formatting"""
    q = replace_unicode_characters(q)
    
    # Handle marks
    clean_q, marks = extract_marks(q)
    marks_text = f"\\hfill ({marks} marks)" if marks != "0" else ""
    
    # Check for diagram/table requirements
    needs_diagram = "[DIAGRAM REQUIRED]" in clean_q.upper()
    needs_table = "[TABLE REQUIRED]" in clean_q.upper()
    
    # Remove markers from the question text
    clean_q = clean_q.replace("[DIAGRAM REQUIRED]", "").replace("[TABLE REQUIRED]", "").strip()
    
    # Generate table if needed
    table_code = generate_table_latex_from_question(clean_q) if needs_table else None
    
    # Process math and text parts separately
    parts = clean_q.split('$')
    for i in range(0, len(parts), 2):
        parts[i] = escape_latex_text(parts[i])
    processed_q = '$'.join(parts)
    
    # Build LaTeX output
    output = f"\\item {processed_q}{marks_text}\n"
    
    if needs_diagram:
        output += f"""
        \\vspace{{0.5cm}}
        \\begin{{center}}
        \\framebox[0.9\\linewidth]{{
        \\parbox{{0.85\\linewidth}}{{
        \\centering
        [DIAGRAM: {clean_q[:50].strip()}...]
        }}
        }}
        \\end{{center}}
        \\vspace{{0.5cm}}
        """
    
    if table_code:
        output += f"\n\\vspace{{0.5cm}}\n{table_code}\n\\vspace{{0.5cm}}\n"
    
    return output

def format_questions(paper_text):
    """Format all questions with proper numbering and spacing"""
    questions = [q.strip() for q in paper_text.strip().split('\n') if q.strip()]
    formatted_questions = []
    
    for i, q in enumerate(questions, 1):
        try:
            formatted = process_question(q)
            formatted_questions.append(formatted)
        except Exception as e:
            print(f"Error processing question {i}: {e}")
            continue
    
    return "\n".join(formatted_questions)

def generate_questions_for_paper(grade, subject, total_marks, difficulty_split, num_questions, syllabus_text=None, sample_text=None):
    prompt = f"""
Generate exactly {num_questions} Cambridge IGCSE-style questions for Grade {grade} {subject}, totaling {total_marks} marks.

Key Requirements:
1. Difficulty Distribution:
   - Easy: {difficulty_split['easy']}% (Recall, Understand)
   - Medium: {difficulty_split['medium']}% (Apply, Analyze)
   - Hard: {difficulty_split['hard']}% (Evaluate, Create)

2. Question Types:
   - Short answer (1-2 marks)
   - Long answer (3-5 marks)
   - Very long answer (6-8 marks, if applicable)
   - Multiple choice (if applicable)
   - Diagram-based (where appropriate)
   - Case study (for higher grades)

3. Formatting Rules:
   - Each question must end with marks in square brackets like [2], [5]
   - For diagram questions, include: "[DIAGRAM REQUIRED]"
   - For table questions, include: "[TABLE REQUIRED]"
   - One question per line, no numbering
   - Use LaTeX formatting for math: $E=mc^2$
   - For chemical equations: \ce{{H2O}}
   - For units: \qty{{5}}{{\meter\\per\\second}}
   - For percentages: 75\%
   - For currency: ₹150 or \$150

4. Content Guidelines:
   - Cover major syllabus topics
   - Include real-world application questions
   - Vary question types appropriately
   - Ensure proper difficulty progression
   - No additional text or explanations
   - Use Blooms taxonomy and prioritize higher-order thinking skills.

Sample Formats:
- "State the law of conservation of energy. [1]"
- "Solve for x: $2x + 5 = 15$ showing all steps. [2]"
- "Explain the process of photosynthesis with a labeled diagram. [5] [DIAGRAM REQUIRED]"
- "Analyze the given economic data and answer the questions: [TABLE REQUIRED] [4]"
- "Compare and contrast mitosis and meiosis. [3]"

Syllabus Context:
{syllabus_text if syllabus_text else 'No specific syllabus provided'}

Sample Reference:
{sample_text if sample_text else 'No sample papers provided'}
"""
    model = genai.GenerativeModel("gemini-2.0-flash")
    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"Error generating questions: {e}"

def generate_question_paper(grade, subject, total_marks, difficulty_split, num_questions, syllabus_path=None, sample_path=None):
    syllabus_text = sample_text = None

    try:
        if syllabus_path:
            syllabus_text = extract_text_from_pdf(syllabus_path) if syllabus_path.endswith(".pdf") else open(syllabus_path, "r", encoding="utf-8").read()
        if sample_path:
            sample_text = extract_text_from_pdf(sample_path) if sample_path.endswith(".pdf") else open(sample_path, "r", encoding="utf-8").read()
    except Exception as e:
        return None, None, None, f"File error: {e}"

    paper_text = generate_questions_for_paper(grade, subject, total_marks, difficulty_split, num_questions, syllabus_text, sample_text)
    if "Error" in paper_text:
        return None, None, None, paper_text

    formatted_questions = format_questions(paper_text)
    date_str = datetime.today().strftime("%B %d, %Y")
    time_str = datetime.today().strftime("%I:%M %p")

    tex_template = f"""\\documentclass[12pt]{{article}}
{LATEX_PACKAGES}
{LATEX_HEADER}

\\title{{\\vspace{{-2cm}}\\textbf{{\\Large {subject} \\\\ Grade {grade} Question Paper}}}}
\\date{{\\vspace{{-5mm}}\\textbf{{Date:}} {date_str} \\\\ \\textbf{{Time:}} {time_str} \\\\ \\textbf{{Maximum Marks:}} {total_marks}}}

\\begin{{document}}
\\maketitle

\\noindent
\\fbox{{\\parbox{{\\textwidth}}{{
\\textbf{{General Instructions:}}
\\begin{{itemize}}[leftmargin=*, nosep]
    \\item All questions are compulsory.
    \\item Marks for each question are indicated against it.
    \\item Answers should be brief and to the point.
    \\item For numerical problems, show all calculations.
    \\item Use of calculators is {'allowed' if int(grade) > 8 else 'not allowed'}.
    \\item Draw diagrams neatly where required.
\\end{{itemize}}
}}}}

\\vspace{{1cm}}
\\begin{{enumerate}}[leftmargin=*, itemsep=1.2cm, topsep=0.5cm]
{formatted_questions}
\\end{{enumerate}}

\\vfill
\\begin{{center}}
\\textit{{--- End of Question Paper ---}}
\\end{{center}}
\\end{{document}}
"""

    tex_path = os.path.join(UPLOAD_DIR, f"Grade{grade}_{subject.replace(' ', '_')}_QP_{datetime.now().strftime('%Y%m%d_%H%M')}.tex")
    pdf_path = tex_path.replace(".tex", ".pdf")

    try:
        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(tex_template)
    except Exception as e:
        return None, None, None, f"LaTeX file write error: {e}"

    # Robust LaTeX compilation
    latex_success = False
    error_log = None
    for attempt in range(3):
        try:
            result = subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", "-output-directory", UPLOAD_DIR, tex_path],
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE, 
                timeout=60,
                check=True
            )
            if os.path.exists(pdf_path):
                latex_success = True
                # Clean up auxiliary files
                for ext in ['.aux', '.log', '.out']:
                    aux_file = pdf_path.replace('.pdf', ext)
                    if os.path.exists(aux_file):
                        os.remove(aux_file)
                break
        except subprocess.TimeoutExpired:
            error_log = "LaTeX compilation timed out"
        except subprocess.CalledProcessError as e:
            error_log = f"LaTeX error (attempt {attempt+1}): {e.stderr.decode(errors='ignore')}"
        except Exception as e:
            error_log = f"Unexpected error: {str(e)}"

    if not latex_success:
        return None, tex_path, None, error_log or "LaTeX compilation failed"

    preview_html = generate_html_preview(grade, subject, total_marks, date_str, paper_text)
    
    return pdf_path, tex_path, preview_html, None

def generate_html_preview(grade, subject, total_marks, date_str, paper_text):
    """Generate a professional HTML preview of the question paper"""
    questions_html = []
    
    for i, q in enumerate(paper_text.splitlines(), 1):
        if not q.strip():
            continue
            
        # Extract marks and clean question
        clean_q, marks = extract_marks(q)
        marks_html = f'<span class="question-marks">{marks} marks</span>' if marks != "0" else ""
        
        # Check for special requirements
        has_diagram = "[DIAGRAM REQUIRED]" in clean_q.upper()
        has_table = "[TABLE REQUIRED]" in clean_q.upper()
        
        # Remove markers from the question text
        clean_q = clean_q.replace("[DIAGRAM REQUIRED]", "").replace("[TABLE REQUIRED]", "").strip()
        
        # Process question text with proper math handling
        processed_q = clean_q
        
        # Convert LaTeX math to MathJax format
        processed_q = re.sub(
            r'\$(.*?)\$', 
            r'<span class="math-tex">\(\1\)</span>', 
            processed_q
        )
        
        # Handle special characters and symbols
        processed_q = processed_q.replace('\\%', '%')
        processed_q = processed_q.replace('\\rupee', '₹')
        processed_q = processed_q.replace('\\degree', '°')
        
        # Build question HTML
        question_html = f"""
        <div class="question">
            <div class="question-number">{i}</div>
            {marks_html}
            <div class="question-text">{processed_q}</div>
        """
        
        if has_diagram:
            question_html += """
            <div class="diagram-placeholder">
                <i class="fas fa-image"></i> Diagram would appear here
            </div>
            """
            
        if has_table:
            question_html += """
            <div class="table-placeholder">
                <i class="fas fa-table"></i> Table would appear here
            </div>
            """
            
        question_html += "</div>"
        questions_html.append(question_html)
    
    return f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{grade} {subject} Question Paper Preview</title>
    <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@300;400;500;700&family=Playfair+Display:wght@700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
    <script src="https://polyfill.io/v3/polyfill.min.js?features=es6"></script>
    <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
    <style>
        :root {{
            --primary: #2c3e50;
            --secondary: #3498db;
            --accent: #e74c3c;
            --light: #f8f9fa;
            --dark: #343a40;
            --border: #dee2e6;
            --success: #28a745;
        }}
        
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        
        body {{
            font-family: 'Roboto', sans-serif;
            line-height: 1.6;
            color: var(--dark);
            background-color: #f5f7fa;
            padding: 0;
        }}
        
        .container {{
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            background-color: white;
            box-shadow: 0 0 20px rgba(0,0,0,0.1);
        }}
        
        .header {{
            background: linear-gradient(135deg, var(--primary), var(--secondary));
            color: white;
            padding: 30px 0;
            margin-bottom: 30px;
            text-align: center;
            border-radius: 5px;
            position: relative;
            overflow: hidden;
        }}
        
        .header::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 5px;
            background: var(--accent);
        }}
        
        .header h1 {{
            font-family: 'Playfair Display', serif;
            font-size: 2.5rem;
            margin-bottom: 5px;
        }}
        
        .header .subtitle {{
            font-size: 1.2rem;
            opacity: 0.9;
        }}
        
        .header .date {{
            font-size: 1rem;
            margin-top: 10px;
            opacity: 0.8;
        }}
        
        .instructions {{
            background-color: var(--light);
            border-left: 4px solid var(--secondary);
            padding: 20px;
            margin-bottom: 30px;
            border-radius: 4px;
            position: relative;
        }}
        
        .instructions h2 {{
            color: var(--primary);
            margin-bottom: 10px;
            font-size: 1.3rem;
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
            color: var(--primary);
            border-bottom: 2px solid var(--secondary);
            padding-bottom: 5px;
            margin-bottom: 20px;
            font-size: 1.5rem;
        }}
        
        .question {{
            background-color: white;
            padding: 25px;
            margin-bottom: 20px;
            border-radius: 5px;
            box-shadow: 0 3px 10px rgba(0,0,0,0.05);
            position: relative;
            border-left: 3px solid var(--secondary);
            transition: transform 0.3s, box-shadow 0.3s;
        }}
        
        .question:hover {{
            transform: translateY(-3px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }}
        
        .question-number {{
            position: absolute;
            left: -15px;
            top: -15px;
            background-color: var(--accent);
            color: white;
            width: 30px;
            height: 30px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            box-shadow: 0 2px 5px rgba(0,0,0,0.2);
        }}
        
        .question-marks {{
            position: absolute;
            right: 20px;
            top: 20px;
            background-color: var(--primary);
            color: white;
            padding: 5px 12px;
            border-radius: 20px;
            font-size: 0.9rem;
            font-weight: 500;
        }}
        
        .question-text {{
            margin-right: 60px;
            font-size: 1.1rem;
            line-height: 1.7;
        }}
        
        .math-tex {{
            font-family: inherit;
            color: var(--primary);
        }}
        
        .mjx-chtml {{
            display: inline-block;
            line-height: 1.2;
            vertical-align: middle;
        }}
        
        .diagram-placeholder {{
            background-color: #f8f9fa;
            border: 2px dashed #adb5bd;
            padding: 30px;
            text-align: center;
            margin: 20px 0;
            border-radius: 5px;
            color: #6c757d;
            font-style: italic;
        }}
        
        .table-placeholder {{
            background-color: #f8f9fa;
            border: 2px dashed #adb5bd;
            padding: 20px;
            text-align: center;
            margin: 20px 0;
            border-radius: 5px;
            color: #6c757d;
            font-style: italic;
        }}
        
        .footer {{
            text-align: center;
            margin-top: 50px;
            padding: 20px;
            color: #6c757d;
            font-size: 0.9rem;
            border-top: 1px solid var(--border);
        }}
        
        @media print {{
            .question {{
                page-break-inside: avoid;
            }}
            .header {{
                -webkit-print-color-adjust: exact;
                print-color-adjust: exact;
            }}
        }}
        
        @media (max-width: 768px) {{
            .container {{
                padding: 15px;
            }}
            .header h1 {{
                font-size: 2rem;
            }}
            .question {{
                padding: 20px 15px;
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
    
    <script>
        // Configure MathJax before it loads
        window.MathJax = {{
            tex: {{
                inlineMath: [['$', '$'], ['\\(', '\\)']],
                displayMath: [['$$', '$$'], ['\\[', '\\]']],
                processEscapes: true,
                packages: {{'[+]': ['mhchem']}}
            }},
            options: {{
                ignoreHtmlClass: 'tex2jax_ignore',
                processHtmlClass: 'tex2jax_process'
            }},
            loader: {{
                load: ['[tex]/mhchem']
            }},
            startup: {{
                ready: function() {{
                    // Fix for dollar signs in non-math contexts
                    MathJax.startup.defaultReady();
                    MathJax.startup.input[0].preFilters.add(function({{math}}) {{
                        // Skip processing if the math is just a single dollar sign
                        if (math.math === '$') return null;
                        return math;
                    }});
                }}
            }}
        }};
        
        document.addEventListener('DOMContentLoaded', function() {{
            // Process any remaining LaTeX expressions
            if (typeof MathJax !== 'undefined' && MathJax.typeset) {{
                MathJax.typesetPromise().catch(function(err) {{
                    console.log('MathJax typeset error:', err.message);
                }});
            }}
        }});
    </script>
</body>
</html>
"""