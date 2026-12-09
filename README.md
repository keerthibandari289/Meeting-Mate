Meeting Mate – AI-Powered Meeting Management System

 📌 Project Description

Meeting Mate is a Generative AI-powered meeting management platform designed to simplify and automate the process of managing meetings. It converts recorded meeting conversations into meaningful transcripts, summaries, key discussion points, action items, decisions, and follow-up tasks.

The application uses AI-powered speech recognition and Large Language Models (LLMs) to reduce the manual effort involved in preparing meeting minutes and tracking responsibilities.

Meeting Mate also supports multilingual translation, allowing users to understand meeting content in different languages. It provides a centralized platform where users can manage their meetings and access previously processed meeting information.

 🎯 Problem Statement

Managing meetings manually involves several challenges:

- Preparing meeting minutes requires considerable time and effort.
- Important discussion points may be missed during meetings.
- Tracking assigned tasks and responsibilities is difficult.
- Decisions and follow-up activities may be forgotten.
- Language differences can create communication barriers.
- Searching and organizing previous meeting information can be difficult.

Meeting Mate addresses these challenges by automating meeting transcription, summarization, action-item extraction, and multilingual translation using Generative AI.

💡 Proposed Solution

Meeting Mate provides an AI-powered solution that processes meeting recordings and automatically generates useful meeting information.

Users can upload meeting audio, generate transcripts, obtain AI-generated summaries, identify important decisions, extract action items, and translate meeting content into supported languages.

 ✨ Key Features

- User Authentication: User registration and secure login.
- Audio Upload:Upload meeting recordings for processing.
- Automatic Transcription:Convert speech into text using Whisper AI.
- AI Meeting Summarization:Generate concise meeting summaries.
- Key Point Extraction:Identify important discussion points.
- Action Item Extraction:Automatically identify tasks and responsibilities.
- Decision Extraction:Extract important decisions made during meetings.
- Follow-up Extraction: Identify follow-up activities.
- Multilingual Translation:Translate meeting transcripts and summaries into supported languages.
- Text-to-Speech: Convert text into speech.
- Meeting History: Access previously processed meetings.
- Calendar and Reminders: Organize meeting-related activities and follow-ups.

 🛠️ Technologies Used

 Frontend
- React.js
- HTML5
- CSS3
- JavaScript
- Tailwind CSS
- Vite
- Axios

Backend
- Python
- FastAPI
- REST APIs
- Pydantic

 Database
- SQLite3

Generative AI and Models
- **Groq Cloud API:** AI model inference platform.
- **Whisper Large V3:** Speech-to-text transcription.
- **GPT-OSS-120B:** Meeting summarization, translation, action-item extraction, decision extraction, and follow-up generation.

Audio Processing
- FFmpeg
- Microsoft Edge Text-to-Speech (TTS)

 Authentication and Security
- JWT Authentication
- Bcrypt Password Hashing

Email Integration
- Resend API (password-reset email integration)

Development and Deployment
- Visual Studio Code
- Git and GitHub
- Vercel – Frontend deployment
- Render – Backend deployment

 🏗️ System Workflow

1. User registers or logs into the application.
2. User uploads a meeting audio recording.
3. The backend validates and processes the audio.
4. FFmpeg is used for audio processing when required.
5. Whisper Large V3 converts the audio into text.
6. The generated transcript is passed to the Groq-hosted GPT-OSS-120B model.
7. The AI generates meeting summaries, key points, action items, decisions, and follow-ups.
8. Meeting content can be translated into the selected language.
9. Processed meeting information is stored in the SQLite database.
10. The frontend displays the generated meeting information to the user.

 🧠 AI Models and Their Applications

| AI Model / Technology |        Application                |
|-----------------------|-----------------------------------|
| Whisper Large V3      | Speech-to-text transcription      |
| GPT-OSS-120B          | Meeting summarization             |
| GPT-OSS-120B          | Action-item extraction            |
| GPT-OSS-120B          | Decision and follow-up extraction |
| GPT-OSS-120B          | Multilingual translation          |
| Microsoft Edge TTS    | Text-to-speech conversion         |

 📂 Project Structure

```text
Meeting-Mate/
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.js
│
├── backend/
│   ├── app/
│   │   ├── api.py
│   │   └── ...
│   ├── data/
│   ├── requirements.txt
│   └── ...
│
├── README.md
└── .gitignore
```

*The structure above is a simplified overview. Refer to the repository for the complete folder structure.*

⚙️ Installation and Setup

 Prerequisites

Install the following before running the project:

- Python
- Node.js and npm
- Git
- FFmpeg
- Groq API key

1. Clone the Repository

```bash
git clone https://github.com/keerthibandari289/Meeting-Mate.git
cd Meeting-Mate
```

2. Backend Setup

```bash
cd backend
```

Create and activate a virtual environment:

```bash
python -m venv venv
```

For Windows:

```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the required environment variables in your backend environment configuration.

Example:

```env
GROQ_API_KEY=your_groq_api_key
SECRET_KEY=your_secret_key
```

Add other required configuration values according to the backend settings.

Start the backend:

```bash
uvicorn app.api:app --reload
```

Backend URL:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

3. Frontend Setup

Open another terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Configure the frontend API base URL in the environment file:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Start the frontend:

```bash
npm run dev
```

Open the application in your browser using the local URL displayed by Vite.

🌐 Live Deployment

- **Frontend:** https://meeting-mate-frontend.vercel.app
- **Backend:** https://meeting-mate-backend.onrender.com
- **Backend Health Check:** https://meeting-mate-backend.onrender.com/health
- **GitHub Repository:** https://github.com/keerthibandari289/Meeting-Mate

🔐 Security

- Passwords are protected using bcrypt hashing.
- JWT-based authentication is used for user authentication.
- API keys are configured through backend environment variables.
- Sensitive configuration files should not be committed to GitHub.

Important: Never upload API keys, passwords, database secrets, or `.env` files to a public repository.

## 🚀 Future Enhancements

- Real-time meeting transcription.
- Live meeting integration with platforms such as Google Meet and Zoom.
- Advanced meeting analytics.
- Improved task assignment and deadline tracking.
- Persistent cloud database integration.
- Docker-based containerization.
- Automated CI/CD pipeline using GitHub Actions.
- Application monitoring using Prometheus and Grafana.

🎓 Project Objective

The main objective of Meeting Mate is to improve meeting productivity by using Generative AI to automate repetitive meeting-management tasks, reduce manual documentation, and make meeting information easier to access and understand.

👩‍💻 Contributors

Developed as an academic project by the Meeting Mate project team.

Project Repository
https://github.com/keerthibandari289/Meeting-Mate

-
