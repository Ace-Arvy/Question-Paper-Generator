# qbp_model.py
import os
import pandas as pd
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
from dotenv import load_dotenv
import logging
import traceback

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("qbp_model.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("QuestionBankPopulator")

load_dotenv()

# QBP uses 2.0-flash model for question bank population
API_KEY = os.getenv("GEMINI_API_KEY")  # 2.0-flash API key

if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Required for question bank population.")

if GENAI_AVAILABLE:
    if hasattr(genai, 'Client'):
        client = genai.Client(api_key=API_KEY)
    else:
        genai.configure(api_key=API_KEY)
        client = None
    print("[OK] Configured Gemini API for question bank population (2.0-flash)")
else:
    client = None

def generate_questions(grade, subject, board, blooms_levels, num_questions, existing_questions, custom_prompt=""):
    try:
        logger.info(f"Generating {num_questions} questions for Grade {grade} {subject} ({board})")
        blooms_str = ", ".join(blooms_levels)
        prompt = f"""Generate exactly {num_questions} questions for {board} {grade} grade {subject} based on the following examples:
{existing_questions}. Use Bloom's taxonomy levels: {blooms_str}.
Output the questions in the following format, all on one line:
- Type: [MCQ/Short Answer/Long Answer/Fill in the Blanks/True or False]
- Bloom: [Bloom's Level — one of: {blooms_str}]
- Question: [Your question text] Options: A) ...; B) ...; C) ...; D) ...;:
- Options: If the question type is MCQ, include options A, B, C, D in a single line, separated by semicolons (e.g., "A) ...; B) ...; C) ...; D) ...;"). Otherwise, leave this blank.
 Do not include newlines between question and options.
 No additional text or formatting is required."""
        if custom_prompt:
            prompt += f"\n\nUser Instructions: {custom_prompt}"
        if client and hasattr(client, 'models'):
            # Using new genai client
            response = client.models.generate_content(
                model='gemini-2.0-flash',
                contents=prompt,
                config=types.GenerateContentConfig(response_modalities=['TEXT'])
            )
        elif GENAI_AVAILABLE:
            # Using standard google.generativeai
            model = genai.GenerativeModel('gemini-2.0-flash')
            response = model.generate_content(prompt)
        else:
            logger.error("Google Generative AI not available")
            return []
        text = response.candidates[0].content.parts[0].text.strip() if response.candidates and response.candidates[0].content.parts else ""
        new_questions = [q.strip() for q in text.split("\n") if q.strip()]
        return new_questions
    except Exception as e:
        logger.error(f"Error generating questions: {e}\n{traceback.format_exc()}")
        raise

def parse_questions(new_questions, default_type="Short Answer", default_bloom="Understand"):
    try:
        logger.info("Parsing generated questions with types and Bloom levels")
        questions, options, types, blooms = [], [], [], []

        for line in new_questions:
            q_type = default_type
            bloom = default_bloom
            question = ""
            option = "NA"

            try:
                # Extract Type, Bloom, Question, Options
                if "- Type:" in line and "- Bloom:" in line and "- Question:" in line:
                    type_split = line.split("- Type:")[1]
                    bloom_split = type_split.split("- Bloom:")
                    qtype = bloom_split[0].strip()
                    
                    q_split = bloom_split[1].split("- Question:")
                    bloom = q_split[0].strip()
                    q_text = q_split[1].strip()

                    # Remove options from question text if present
                    if "Options:" in q_text:
                        question_part, option_part = q_text.split("Options:", 1)
                        question = question_part.strip()
                        option = option_part.strip()
                        if option and not option.endswith(";"):
                            option += ";"
                    else:
                        question = q_text.strip()
                        option = "NA"

                    q_type = qtype
            except Exception as pe:
                logger.warning(f"Partial parsing error: {pe}")
                question = line.strip()

            # Remove any lingering "- Options:" from the question field
            if "Options:" in question:
                question = question.split("Options:")[0].strip()

            questions.append(question)
            options.append(option)
            types.append(q_type)
            blooms.append(bloom)

        return questions, options, types, blooms
    except Exception as e:
        logger.error(f"Error parsing questions with Bloom level: {e}\n{traceback.format_exc()}")
        return [], [], [], []

def read_existing_question_bank(file_path):
    try:
        logger.info(f"Reading existing question bank: {file_path}")
        df = pd.read_excel(file_path)
        
        # Normalize column names by stripping whitespace and converting to lowercase
        df.columns = df.columns.str.strip().str.lower()
        
        # Define the required columns in lowercase
        required_columns = ["question", "question type", "marks", "topic"]

        # Check if all required columns are present
        for column in required_columns:
            if column not in df.columns:
                raise KeyError(f"Column '{column}' not found in the uploaded question bank.")
        
        logger.info("Question bank loaded successfully")
        return df
    except Exception as e:
        logger.error(f"Error reading question bank: {e}\n{traceback.format_exc()}")
        raise

def populate_question_bank(grade, subject, board, blooms_levels, question_bank_path, num_questions, custom_prompt=""):
    try:
        logger.info(f"Populating question bank for Grade {grade} {subject}")
        df_existing = read_existing_question_bank(question_bank_path)

        # Ensure columns are in the correct order and names
        expected_columns = [
            "grade", "subject", "topic", "question type", "board",
            "blooms level", "marks", "question", "options"
        ]
        # Add missing columns if any (with empty values)
        for col in expected_columns:
            if col not in df_existing.columns:
                df_existing[col] = ""

        # Get existing questions and question types
        existing_questions = df_existing["question"].tolist()
        existing_types = df_existing["question type"].tolist()

        # Determine the most common question type
        question_type_counts = pd.Series(existing_types).value_counts()
        most_common_question_type = question_type_counts.idxmax() if not question_type_counts.empty else "Short Answer"

        # Generate new questions
        new_questions = generate_questions(
            grade, subject, board, blooms_levels, num_questions,
            existing_questions[:10],  # Use first 10 as examples
            custom_prompt
        )

        questions, options, types, blooms = parse_questions(new_questions, most_common_question_type)

        # Sample topics and marks from existing data, or fill with empty if not enough
        topics = df_existing["topic"].sample(n=len(questions), replace=True).tolist() if "topic" in df_existing else ["" for _ in questions]
        marks = df_existing["marks"].sample(n=len(questions), replace=True).tolist() if "marks" in df_existing else ["" for _ in questions]

        # Prepare new data in the exact column order and naming
        df_new = pd.DataFrame({
            "grade": [grade] * len(questions),
            "subject": [subject] * len(questions),
            "topic": topics,
            "question type": types,
            "board": [board] * len(questions),
            "blooms level": blooms,
            "marks": marks,
            "question": questions,
            "options": options
        })

        # Reorder columns to match the expected order
        df_new = df_new[expected_columns]
        df_existing = df_existing[expected_columns]

        # Combine with existing data
        df_combined = pd.concat([df_existing, df_new], ignore_index=True)

        # Save the populated question bank
        populated_excel_path = f"uploads/Populated_Grade{grade}_{subject}_question_bank.xlsx"
        df_combined.to_excel(populated_excel_path, index=False)

        logger.info(f"Question bank populated successfully: {populated_excel_path}")
        return populated_excel_path
    except Exception as e:
        logger.error(f"Error populating question bank: {e}\n{traceback.format_exc()}")
        raise