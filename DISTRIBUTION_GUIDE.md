# QPG Distribution Guide

## Overview
Question Paper Generator (QPG) is now ready for distribution. This guide explains how to share the application with others.

## Distribution Options

### Option 1: Professional Installer (Recommended)
- **File**: `QPG_Installer.exe`
- **Size**: ~50-100 MB
- **Requirements**: Windows 10/11
- **Installation**: Double-click to install, creates Start Menu shortcuts
- **Uninstall**: Available through Windows Add/Remove Programs

### Option 2: Portable Version
- **Folder**: `dist\QPG\`
- **Size**: ~150-200 MB
- **Requirements**: Windows 10/11
- **Usage**: Run `QPG.exe` directly, no installation needed
- **Advantages**: No admin rights required, can run from USB drive

## How to Share

### For End Users (Recommended)
1. Share `QPG_Installer.exe`
2. Users double-click to install
3. Application appears in Start Menu as "Question Paper Generator"

### For Technical Users
1. Share the entire `dist\QPG\` folder
2. Users run `QPG.exe` directly
3. Can be placed anywhere on the system

## Usage Modes

### Desktop Application Mode (Default)
```bash
QPG.exe
```
- Native desktop application
- Better performance
- Integrated file handling
- Recommended for regular use

### Browser Mode
```bash
QPG.exe --browser
```
- Runs in web browser
- Useful for troubleshooting
- Compatible with older systems

## System Requirements

### Minimum Requirements
- **OS**: Windows 10 (64-bit)
- **RAM**: 4 GB
- **Storage**: 500 MB free space
- **Internet**: Required for AI features

### Recommended Requirements
- **OS**: Windows 11 (64-bit)
- **RAM**: 8 GB or more
- **Storage**: 1 GB free space
- **Internet**: Stable broadband connection

## Features Available to Users

### Question Bank Generation
- Multiple question types (MCQ, Short Answer, Long Answer, etc.)
- Bloom's Taxonomy levels
- Custom prompts and instructions
- Export to Excel/Word formats
- AI-powered image generation

### Question Paper Generation
- Professional exam paper formats
- AUS/AGA template support
- Difficulty level distribution
- LaTeX output for mathematical content
- PDF generation

### AI Assistant
- Conversational AI for academic help
- File upload support (PDF, Word, Excel, Images)
- Context-aware responses
- Exam paper generation through chat

### Upload & Enhance
- Enhance existing question banks
- AI-powered content analysis
- Bulk question processing

## User Setup Instructions

### First-Time Setup
1. Install the application using `QPG_Installer.exe`
2. Launch "Question Paper Generator" from Start Menu
3. The application will create necessary folders automatically
4. Configure API keys if needed (see Configuration section)

### Configuration
Users need to set up their Gemini API key:

1. **Desktop Mode**: 
   - Create `.env` file in application data folder
   - Add: `GEMINI_API_KEY=your_api_key_here`

2. **Portable Mode**:
   - Create `.env` file in the same folder as `QPG.exe`
   - Add: `GEMINI_API_KEY=your_api_key_here`

### Getting API Keys
1. Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a new API key
3. Copy the key to the `.env` file

## Troubleshooting

### Common Issues

#### Application Won't Start
- **Solution**: Run as Administrator
- **Alternative**: Use browser mode: `QPG.exe --browser`

#### Missing API Key Error
- **Solution**: Create `.env` file with `GEMINI_API_KEY=your_key`
- **Location**: Same folder as QPG.exe or user's AppData folder

#### Antivirus False Positive
- **Solution**: Add QPG.exe to antivirus exclusions
- **Note**: This is common with PyInstaller applications

#### Slow Performance
- **Solution**: Ensure stable internet connection
- **Alternative**: Close other applications to free up RAM

### Support Information
- **Developer**: Arvind Menon
- **LinkedIn**: [Arvind Menon](https://www.linkedin.com/in/arvind-menon-458669193/)
- **GitHub**: [QPG Repository](https://github.com/Ace-Arvy/QPG)
- **Email**: arvi2103@gmail.com

## Version Information
- **Version**: 1.0.0
- **Build Date**: 2025
- **Platform**: Windows 10/11 (64-bit)
- **Framework**: Python 3.11, Flask, PyWebView

## License
MIT License - Free for personal and commercial use.

## Distribution Checklist

Before sharing the application:

- [ ] Test both desktop and browser modes
- [ ] Verify all features work correctly
- [ ] Include this distribution guide
- [ ] Provide sample `.env` file template
- [ ] Test installation on clean Windows system
- [ ] Verify uninstaller works correctly

## File Structure for Distribution

```
QPG_Distribution/
├── QPG_Installer.exe          # Professional installer
├── dist/QPG/                  # Portable version
│   ├── QPG.exe               # Main executable
│   ├── templates/            # Web templates
│   ├── static/               # CSS, JS, images
│   └── [other files]         # Dependencies
├── DISTRIBUTION_GUIDE.md     # This file
├── LICENSE.txt               # License information
└── sample.env                # API key template
```

## Success Metrics

The application is considered successfully distributed when:
- Users can install without technical assistance
- All core features work out of the box
- Performance is acceptable on target systems
- Users can generate question papers and banks
- AI features respond correctly with valid API keys

---

**Created by Arvind Menon**  
*EduTech Solutions - Making Education Technology Accessible*