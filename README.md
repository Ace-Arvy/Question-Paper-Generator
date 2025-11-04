# Question Paper Generator (QPG)

> **Created by Arvind Menon** - A comprehensive AI-powered solution for educational assessment creation

A modern AI-powered application for generating question papers and question banks using Google's Gemini AI. Built with Flask and designed for educators, this tool streamlines the creation of academic assessments with support for multiple question types, difficulty levels, and export formats.

## 👨‍💻 About the Creator

**Arvind Menon** is the sole creator and developer of this entire project. This application represents a comprehensive solution for modern educational assessment needs, combining advanced AI capabilities with user-friendly design.

- **LinkedIn**: [Arvind Menon](https://www.linkedin.com/in/arvind-menon-458669193/)
- **Project Vision**: Empowering educators worldwide with AI-assisted assessment tools

## Features

### 🎯 Core Functionality
- **Question Bank Generation**: Create comprehensive question banks with multiple question types
- **Question Paper Generation**: Generate complete question papers with customizable difficulty distribution
- **AI Chat Assistant**: Interactive AI assistant for educational content creation
- **Multi-format Support**: Export to Excel, Word, and LaTeX formats
- **Template Support**: Built-in AUS and AGA exam paper templates

### 📚 Question Types Supported
- Multiple Choice Questions (MCQ)
- Short Answer Questions
- Long Answer Questions
- Numerical/Calculation Problems
- True/False Questions
- Fill in the Blanks
- Match the Following

### 🎨 User Interface
- Modern, responsive web interface
- Dark/Light mode support
- Real-time preview capabilities
- Drag-and-drop file uploads
- Interactive chat interface

### 📄 File Format Support
- **Documents**: PDF, DOC, DOCX, TXT
- **Spreadsheets**: XLS, XLSX
- **Presentations**: PPT, PPTX
- **Images**: JPG, JPEG, PNG, BMP, TIFF (with OCR support)

## Installation

### Prerequisites
- Python 3.8 or higher
- Google Gemini API key

### Quick Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd QPG
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure API Keys**
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   GEMINI_MODEL=gemini-2.0-flash
   FLASK_SECRET_KEY=your_secret_key_here
   ```

4. **Run the application**
   
   **Local Development:**
   ```bash
   python app.py
   ```
   The application will be available at `http://localhost:5000`

   **Network Server (Multi-user Access):**
   ```bash
   python serve.py
   ```
   The application will be available at `http://your-ip:8080` for network access

### Running Modes

#### Desktop Mode
To run as a desktop application:
```bash
python app.py --browser
```

#### Network Server Mode
To enable access from other computers on your network:

**Windows:**
```bash
start_network_server.bat
```

**Linux/Mac:**
```bash
./start_network_server.sh
```

**Manual:**
```bash
python serve.py --host 0.0.0.0 --port 8080
```

#### Network Server Options
```bash
python serve.py --help                    # Show all options
python serve.py --port 5000               # Custom port
python serve.py --host 192.168.1.100     # Specific IP
python serve.py --threads 8               # More threads for better performance
```

## Usage

### Question Bank Generation
1. Navigate to the Question Generation page
2. Fill in the required details (Grade, Subject, Topic)
3. Select question types and specify marks/counts
4. Upload syllabus files (optional)
5. Choose export format and generate

### Question Paper Creation
1. Go to the Question Paper page
2. Specify paper details and difficulty distribution
3. Upload question bank or let AI generate content
4. Select template (Default, AUS, or AGA)
5. Generate and download

### AI Chat Assistant
1. Access the Chat interface
2. Ask questions about educational content
3. Request specific exam paper formats (AUS/AGA)
4. Upload files for content analysis

## Templates

### AUS Template
- Section A: Multiple Choice Questions
- Section B: 10-mark questions with subparts
- Professional formatting with school branding

### AGA Template
- Flexible question structure
- Marks distribution support
- Academic formatting standards

## API Endpoints

- `GET /` - Home page
- `GET /chat` - Chat interface
- `POST /api/chat` - Chat API
- `POST /api/chat/upload` - File upload for chat
- `GET/POST /generate_questions` - Question bank generation
- `GET/POST /generate_paper` - Question paper generation

## Configuration

### Environment Variables
- `GEMINI_API_KEY`: Your Google Gemini API key
- `GEMINI_MODEL`: Model to use (default: gemini-2.0-flash)
- `FLASK_SECRET_KEY`: Flask session secret key
- `TESSERACT_CMD`: Path to Tesseract OCR executable (optional)

### Supported Models
- `gemini-2.0-flash` (recommended)
- `gemini-2.5-flash`
- `gemini-2.5-pro`

## Network Access Setup

### Enabling Multi-User Access

QPG can be configured to allow access from multiple computers on your network using the built-in Waitress WSGI server.

#### Quick Start (Network Mode)
1. **Start the network server:**
   ```bash
   python serve.py
   ```

2. **Access from other devices:**
   - Find your computer's IP address (displayed when server starts)
   - On other devices, open: `http://YOUR-IP:8080`

#### Network Configuration
- **Firewall**: Ensure your firewall allows connections on the chosen port (default: 8080)
- **Network**: All devices must be on the same local network
- **Security**: The server binds to all interfaces (0.0.0.0) by default for network access

#### Advanced Network Options
```bash
# Custom port
python serve.py --port 5000

# Specific network interface
python serve.py --host 192.168.1.100

# High-performance setup
python serve.py --threads 8 --port 8080

# Debug mode
python serve.py --debug
```

### Network Security Notes
- The server is designed for local network use
- For internet access, consider using a reverse proxy (nginx, Apache)
- Always use HTTPS in production environments
- Monitor server logs for security

## Building Executable

To create a standalone executable:

1. **Install PyInstaller** (already included in requirements.txt)

2. **Build the executable**
   ```bash
   python build_windows_optimized.bat
   ```

3. **Find the executable** in the `dist` folder

## Project Structure

```
QPG/
├── app.py                 # Main Flask application
├── qp_model.py           # Question paper generation logic
├── qg_model.py           # Question bank generation logic
├── qbp_model.py          # Question bank population logic
├── imagen.py             # Image generation utilities
├── requirements.txt      # Python dependencies
├── .env                  # Environment configuration
├── templates/            # HTML templates
│   ├── index.html
│   ├── chat.html
│   ├── question_generation.html
│   ├── question_paper.html
│   ├── preview.html
│   └── upload_question_bank.html
├── static/               # CSS, JS, and assets
│   ├── style.css
│   ├── script.js
│   └── app_icon.ico
└── uploads/              # File upload directory
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For support and questions:
- Check the documentation
- Review the code comments
- Create an issue on GitHub

## 🏆 Credits & Acknowledgments

### Project Creator
**Arvind Menon** - Sole Creator & Developer
- **Role**: Full-stack development, AI integration, UI/UX design, system architecture
- **Contribution**: 100% of the codebase, documentation, and project vision
- **Contact**: [LinkedIn Profile](https://www.linkedin.com/in/arvind-menon-458669193/)

### Project Highlights
This project represents months of dedicated development work, including:
- Advanced AI integration with Google Gemini
- Modern web application architecture
- Comprehensive LaTeX processing system
- Multi-format document handling
- Professional exam paper templates (AUS/AGA)
- Responsive UI/UX design
- Production-ready deployment system

### Recognition
If you find this project helpful, please:
- ⭐ Star the repository
- 🔗 Connect with Arvind on LinkedIn
- 📢 Share with fellow educators
- 💡 Provide feedback for improvements

## Changelog

### Latest Version
- Added AUS and AGA exam paper templates
- Enhanced UI/UX with modern design
- Improved file handling and OCR support
- Streamlined project structure
- Production-ready deployment
- AI-powered question bank selection
- Enhanced blueprint-based question generation
