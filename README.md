# 🥐 Bakery AI Chatbot

An intelligent, conversational chatbot designed for a bakery. This project uses Natural Language Processing (NLP) and collaborative filtering to provide product recommendations, answer customer queries, and remember conversation context.

## ✨ Features

*   **Conversational Memory:** Remembers the context of the conversation to provide natural, flowing interactions (`conversation_memory.py`).
*   **Smart Recommendations:** Uses collaborative filtering to suggest bakery items based on user preferences (`collaborative_filtering.py`).
*   **Semantic Search:** Utilizes a Sentence-BERT (SBERT) engine to understand the intent behind user queries, even if exact keywords aren't used (`sbert_engine.py`).
*   **Learning Engine:** Continuously improves responses based on interactions (`learning_engine.py`).
*   **Admin Dashboard:** Includes secure routes for managing menu items, viewing analytics, and managing the bot (`admin_routes.py`).
*   **Web Interface:** A clean, user-friendly frontend built with HTML/CSS/JS (`templates/`, `static/`).

## 📁 Project Structure

Here is a brief overview of the core files:

*   `app.py`: The main entry point for the web application (likely Flask or FastAPI).
*   `admin_routes.py`: Handles backend logic for the admin panel.
*   `bakery.py`: Core bakery logic and product management.
*   `collaborative_filtering.py`: The recommendation engine algorithm.
*   `conversation_memory.py`: Manages chat history and context.
*   `database.py`: Database connection and ORM queries.
*   `learning_engine.py`: Logic for the bot's machine learning components.
*   `menu_data.py`: Static or initial data for the bakery menu.
*   `sbert_engine.py`: Implementation of the Sentence-BERT model for NLP.
*   `dataset/`: Folder containing training data or product information.
*   `templates/` & `static/`: Frontend HTML files and styling/scripts.

## 🚀 Getting Started

Follow these steps to run the chatbot on your local machine.

### Prerequisites

*   Python 3.8 or higher
*   pip (Python package installer)
*   Git

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/jenesis-maharjan/bakery-ai-chatbot.git
   cd bakery-ai-chatbot
2. **Set up a virtual environment:**
    python -m venv venv
     Windows:
    venv\Scripts\activate
     Mac/Linux:
    source venv/bin/activate
3. **Install dependencies:**
   pip install -r requirements.txt
4. **Run the app:**
   python app.py

***

**Reminder:** Don't forget to generate `requirements.txt` before pushing (`pip freeze > requirements.txt`).
  
