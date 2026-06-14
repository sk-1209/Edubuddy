import random
import re
import gradio as gr
from pypdf import PdfReader

# This matches the package namespace exactly, clearing Pylance error lines
import google.genai as genai
from google.genai import types

# --- CONFIGURATION ---
# IMPORTANT: Paste your actual Google Gemini API Key inside these quotes!
import os
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")


# Initialize the official Google GenAI Client safely
try:
    if GEMINI_API_KEY and "YOUR" not in GEMINI_API_KEY:
        client = genai.Client(api_key=GEMINI_API_KEY)
    else:
        client = None
except Exception as e:
    print(f"Failed to initialize Gemini Client: {e}")
    client = None


def extract_text_from_pdf(file_obj):
    """Safely extracts text from the uploaded PDF file up to 5 pages."""
    if file_obj is None:
        return ""
    try:
        reader = PdfReader(file_obj.name)
        extracted_text = ""
        for i, page in enumerate(reader.pages):
            if i >= 5: 
                break
            text = page.extract_text()
            if text:
                extracted_text += text + "\n"
        return extracted_text.strip()
    except Exception as e:
        return f"Error reading file: {str(e)}"


def get_initial_state():
    """Defines the student's quiz session data structure."""
    return {
        "pdf_text": "",
        "current_question": "",
        "correct_answer": "",
        "score": 0,
        "total_questions": 0
    }


def generate_ai_question(text):
    """Generates a reading comprehension question over the active Gemini API with absolute bug-free parsing."""
    if not text:
        return {"question": "No text extracted from PDF.", "answer": ""}
        
    if not client:
        return {"question": "❌ API Error: Please paste a valid Gemini API Key into line 11 of appv1.py!", "answer": "error"}

    # Randomise text selection so sequential questions focus on unique segments
    text_length = len(text)
    start_idx = random.randint(0, max(0, text_length - 2000))
    text_segment = text[start_idx:start_idx + 2000]

    system_instruction = (
        "You are EduBuddy, a school tutor. Read the text provided and create exactly ONE specific reading comprehension question and its short answer. "
        "You MUST format your response exactly like the example below, with no asterisks and matching labels:\n"
        "QUESTION: [your question here]\n"
        "ANSWER: [your answer here]"
    )

    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=f"Text context:\n{text_segment}",
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.7,
                max_output_tokens=150
            )
        )
        ai_response = response.text.strip()
        
        # Strip out any potential markdown asterisks the model might inject
        clean_response = ai_response.replace("*", "")
        
        # ADVANCED BUG-FREE PARSING: Uses regular expressions to scan text flags safely
        question_match = re.search(r'(?i)QUESTION:\s*(.*)', clean_response)
        answer_match = re.search(r'(?i)ANSWER:\s*(.*)', clean_response)
        
        question = ""
        answer = ""
        
        if question_match:
            # Isolate the text and clear any hanging trailing labels safely without list bugs
            raw_q = question_match.group(1)
            # Remove ANSWER label if it was appended on the same line
            raw_q = re.split(r'(?i)ANSWER:', raw_q)[0]
            question = raw_q.strip()
            
        if answer_match:
            raw_a = answer_match.group(1)
            # Remove QUESTION label if it was appended on the same line
            raw_a = re.split(r'(?i)QUESTION:', raw_a)[0]
            answer = raw_a.strip()

        # If regex captured the elements safely, pass it over to the UI layout
        if question and answer:
            return {"question": f"✨ {question}", "answer": answer}
            
        # Line-by-line fallback parsing if regex misses an unusual layout variance
        for line in clean_response.split("\n"):
            if line.upper().startswith("QUESTION:"):
                question = line[9:].strip()
            elif line.upper().startswith("ANSWER:"):
                answer = line[7:].strip()
                
        if question and answer:
            return {"question": f"✨ {question}", "answer": answer}
            
    except Exception as e:
        return {"question": f"❌ Google API Error: {str(e)[:100]}", "answer": "error"}
        
    # Smart structural fallback that references text content dynamically if parsing layout completely shifts
    fallback_words = [w for w in re.findall(r'\b[A-Za-z]{6,}\b', text_segment) if len(w) > 5]
    random_keyword = random.choice(fallback_words) if fallback_words else "the passage context"
    
    return {
        "question": f"✨ Based on the section you just read, explain how the author defines or describes the concept of '{random_keyword}'.", 
        "answer": f"Explanation of {random_keyword}"
    }


def process_pdf_and_start(pdf_file, state):
    """Triggers when user uploads a document."""
    if not pdf_file:
        return "❌ Error: Please upload a PDF first.", state, "No question loaded.", "Score: 0/0"
    
    state = get_initial_state()
    extracted = extract_text_from_pdf(pdf_file)
    
    if not extracted:
        return "❌ Failed to read document text safely.", state, "No question loaded.", "Score: 0/0"
    
    state["pdf_text"] = extracted
    
    # Generate the first pure API question
    q_data = generate_ai_question(state["pdf_text"])
    state["current_question"] = q_data["question"]
    state["correct_answer"] = q_data["answer"]
    
    return "Base App Initialized! Pure Cloud API Quiz Started.", state, state["current_question"], "Score: 0/0"


def handle_answer(user_answer, state):
    """Grades the student's answer over the cloud API and pulls the next question."""
    if not state["pdf_text"]:
        return "Upload a PDF first!", state, "No question loaded.", "Score: 0/0", ""
    if not user_answer:
        return "Type an answer first.", state, state["current_question"], f"Score: {state['score']}/{state['total_questions']}", ""

    state["total_questions"] += 1
    correct = state["correct_answer"]
    feedback = "❌ API Grading failed due to network glitch."
    
    if client and "error" not in correct:
        system_instruction = (
            "You are a school teacher grading a quiz. Is the Student Answer conceptually correct when compared to the Target Answer? "
            "You must start your response with exactly 'YES' or 'NO' followed by a short one-sentence explanation."
        )
        try:
            # Query Gemini API to semantically evaluate the user answer context
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=f"Target Answer: {correct}\nStudent Answer: {user_answer}",
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.2,
                    max_output_tokens=100
                )
            )
            judgment = response.text.strip()
            
            if "YES" in judgment.upper():
                state["score"] += 1
                feedback = f"🎉 Correct!\nEduBuddy's Guide: {judgment.replace('YES','').replace('Yes','').strip()}"
            else:
                feedback = f"❌ Not quite right.\nTarget Answer: {correct}\nEduBuddy's Guide: {judgment.replace('NO','').replace('No','').strip()}"
            
        except Exception as e:
            feedback = f"❌ Grading API Timeout: {str(e)[:50]}"

    # Fetch a brand new unique question from the API
    q_data = generate_ai_question(state["pdf_text"])
    state["current_question"] = q_data["question"]
    state["correct_answer"] = q_data["answer"]
    
    return feedback, state, state["current_question"], f"Score: {state['score']}/{state['total_questions']}", ""


# --- GRADIO INTERFACE LAYOUT ---
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 🎓 EduBuddy AI: PDF Reading Comprehension Tutor")
    gr.Markdown("An adaptive educational agent utilizing Google Gemini's high-speed developer API tier.")
    
    session_state = gr.State(get_initial_state)
    
    with gr.Row():
        with gr.Column():
            pdf_input = gr.File(label="Upload Educational PDF", file_types=[".pdf"])
            load_btn = gr.Button("Analyze PDF & Start", variant="secondary")
            status_box = gr.Textbox(label="System Status", value="Awaiting PDF upload...", interactive=False)
            score_display = gr.Label(value="Score: 0/0")
            
        with gr.Column():
            question_box = gr.Textbox(label="EduBuddy's Question", interactive=False)
            answer_box = gr.Textbox(label="Your Answer Here", placeholder="Type response...")
            submit_btn = gr.Button("Submit Answer", variant="primary")
            feedback_box = gr.Textbox(label="Grading Feedback", interactive=False)

    load_btn.click(
        fn=process_pdf_and_start,
        inputs=[pdf_input, session_state],
        outputs=[status_box, session_state, question_box, score_display]
    )
    
    submit_btn.click(
        fn=handle_answer,
        inputs=[answer_box, session_state],
        outputs=[feedback_box, session_state, question_box, score_display, answer_box]
    )

if __name__ == "__main__":
    demo.launch(server_name="localhost", server_port=9000, inbrowser=True)
