import os
import pandas as pd
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

def generate_questions(grade, subject, difficulty, num_questions, existing_questions):
    prompt = f"""Generate exactly {num_questions} questions for ICSE {grade} grade {subject} based on the following examples:
    {existing_questions}. Ensure the questions match the difficulty level: {difficulty}.
    Output the questions in the following format:
    - Question: The question text.
    - Options: If the question type is MCQ, include options A, B, C, D. Otherwise, leave this blank.
No additional text or formatting is required."""

    model = genai.GenerativeModel('gemini-2.0-flash')
    response = model.generate_content(prompt)

    new_questions = [q.strip() for q in response.text.split("\n") if q.strip()]

    return new_questions

def parse_questions(new_questions, question_type):
    questions = []
    options = []
    for question in new_questions:
        if question_type == "MCQ" and "Options:" in question:
            question_text, option_text = question.split("Options:", 1)
            questions.append(question_text.strip())
            options.append(option_text.strip())
    else:
        questions.append(question.strip())
        options.append("NA")
    return questions, options

def read_existing_question_bank(file_path):
    df = pd.read_excel(file_path, header=3)
    
    # Normalize column names by stripping whitespace and converting to lowercase
    df.columns = df.columns.str.strip().str.lower()
    
    # Define the required columns in lowercase
    required_columns = ["question", "question type", "marks"]

    # Check if all required columns are present
    for column in required_columns:
        if column not in df.columns:
            raise KeyError(f"Column '{column}' not found in the uploaded question bank.")
    
    return df

def populate_question_bank(grade, subject, difficulty, question_bank_path, num_questions):
    try:
        df_existing = read_existing_question_bank(question_bank_path)

        # Access columns using normalized names
        existing_questions = df_existing["question"].tolist()
        existing_types = df_existing["question type"].tolist()
        last_question_type = existing_types[-1] if existing_types else "NA"

        new_questions = generate_questions(grade, subject, difficulty, num_questions, existing_questions)

        questions, options = parse_questions(new_questions, last_question_type)

        min_length = min(len(questions), len(existing_types), len(df_existing["marks"]), len(df_existing["topic"]))
        questions = questions[:min_length]
        options = options[:min_length]
        existing_types = existing_types[:min_length]
        marks = df_existing["marks"][:min_length].tolist()
        topics = df_existing["topic"][:min_length].tolist()

        df_new = pd.DataFrame({
            "Grade": [grade] * len(questions),
            "Subject": [subject] * len(questions),
            "Topic": topics,
            "Question Type": existing_types,
            "Difficulty": [difficulty] * len(questions),
            "Marks": marks,
            "Question": questions,
            "Options": options
        })

        df_combined = pd.concat([df_existing, df_new], ignore_index=True)

        populated_excel_path = f"uploads/Populated_Grade{grade}_{subject}_question_bank.xlsx"
        df_combined.to_excel(populated_excel_path, index=False)

        return populated_excel_path
    except Exception as e:
        print(f"Error: {e}")
        raise