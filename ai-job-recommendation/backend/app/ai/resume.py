"""Extract observed text and phrase matches; never infer degrees or experience."""
from functools import lru_cache
import io
import re
import zipfile
from fastapi import HTTPException

SKILLS = {
 'Python':['python'], 'Java':['java'], 'JavaScript':['javascript','java script'],
 'TypeScript':['typescript'], 'React':['react','react.js','reactjs'], 'Node.js':['node.js','nodejs'],
 'SQL':['sql'], 'PostgreSQL':['postgresql','postgres'], 'MySQL':['mysql'], 'MongoDB':['mongodb'],
 'HTML':['html'], 'CSS':['css'], 'Django':['django'], 'FastAPI':['fastapi'], 'Flask':['flask'],
 'Git':['git'], 'Docker':['docker'], 'AWS':['aws','amazon web services'], 'Azure':['azure'],
 'Machine Learning':['machine learning'], 'Data Analysis':['data analysis'], 'Pandas':['pandas'],
 'NumPy':['numpy'], 'TensorFlow':['tensorflow'], 'PyTorch':['pytorch'], 'Excel':['excel'],
 'Power BI':['power bi'], 'Tableau':['tableau'], 'C++':['c++'], 'C#':['c#'], 'Figma':['figma'],
 'Communication':['communication'], 'Leadership':['leadership'], 'Teamwork':['teamwork'],
 'Problem Solving':['problem solving','problem-solving'], 'Scrum':['scrum']
}

def validate_file(data, suffix):
    if suffix == '.pdf':
        if not data.startswith(b'%PDF-'):
            raise HTTPException(422,'The file is not a valid PDF')
        return 'application/pdf'
    if suffix == '.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if 'word/document.xml' not in archive.namelist() or sum(x.file_size for x in archive.infolist()) > 25_000_000 or len(archive.infolist()) > 1000:
                    raise ValueError('Invalid or oversized DOCX archive')
        except (zipfile.BadZipFile, ValueError):
            raise HTTPException(422,'The file is not a valid, safely sized DOCX')
        return 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    raise HTTPException(422,'Only PDF and DOCX files are accepted')

def extract_text(data, suffix):
    validate_file(data,suffix)
    try:
        if suffix == '.pdf':
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > 100:
                raise HTTPException(422,'Use an unencrypted resume with at most 100 pages')
            text = '\n'.join(page.extract_text() or '' for page in reader.pages)
        else:
            from docx import Document
            document = Document(io.BytesIO(data))
            text = '\n'.join([p.text for p in document.paragraphs] + [cell.text for table in document.tables for row in table.rows for cell in row.cells])
        if not text.strip():
            raise HTTPException(422,'No readable text found. Scanned PDFs need OCR before upload')
        if len(text) > 150000:
            raise HTTPException(422,'Resume text exceeds processing limits')
        return text
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422,'Could not read this document; export it again as PDF or DOCX')

@lru_cache
def language():
    import spacy
    nlp = spacy.blank('en')
    nlp.add_pipe('sentencizer')
    return nlp

def detect_skills(text):
    # Explicit phrase boundaries avoid matches such as Java within JavaScript.
    return [name for name,aliases in SKILLS.items() if any(re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',text,re.I) for alias in aliases)]

def clean_val(v):
    if v is None:
        return "Not provided"
    s = str(v).strip()
    if not s or s.lower() in ("null", "none", "n/a", "na", "not specified", "unknown", ""):
        return "Not provided"
    return s

def clean_list(items):
    if not items or not isinstance(items, list):
        return []
    cleaned = []
    for x in items:
        s = str(x).strip()
        if s and s.lower() not in ("null", "none", "n/a", "na", "not provided", "not specified"):
            cleaned.append(s)
    return cleaned

def analyze_with_groq(text):
    import logging
    from app.core import settings
    from app.services.groq_service import GroqServiceError, analyze_resume_with_groq

    if not settings.GROQ_API_KEY:
        return None
    try:
        result = analyze_resume_with_groq(text)
        rule_skills = detect_skills(text)
        combined_tech = list(dict.fromkeys((result.get("technical_skills") or []) + rule_skills))
        soft_skills = result.get("soft_skills") or []
        result["technical_skills"] = combined_tech
        result["skills"] = list(dict.fromkeys(combined_tech + soft_skills))
        return result
    except GroqServiceError as exc:
        logging.warning("Groq AI resume analysis failed (%s); falling back to rule-based NLP", exc)
    except Exception as exc:
        logging.warning("Unexpected Groq resume analysis failure (%s); falling back to rule-based NLP", exc)
    return None

def analyze_text(text):
    # Try Groq AI analysis first
    groq_result = analyze_with_groq(text)
    if groq_result:
        return groq_result

    # Fallback to local rule-based NLP extraction
    doc = language()(text)
    sections = {'education':[], 'experience':[], 'projects':[], 'certifications':[]}
    headings = {'education':'education','academic qualifications':'education','qualifications':'education',
                'experience':'experience','work experience':'experience','internships':'experience',
                'projects':'projects','personal projects':'projects','certifications':'certifications','certificates':'certifications'}
    section = None
    for line in text.splitlines():
        stripped = line.strip()
        key = stripped.lower().rstrip(':')
        if key in headings:
            section = headings[key]
        elif key in ('skills','technical skills','summary','objective','contact','interests','languages'):
            section = None
        elif stripped and section:
            sections[section].append(stripped)
    # Only literal education/experience statements are included outside sections.
    for sentence in doc.sents:
        raw = sentence.text.strip()
        if re.search(r'\b(bachelor|master|b\.tech|m\.tech|b\.sc|m\.sc|b\.e\.|ph\.?d|diploma)\b',raw,re.I) and not sections['education']:
            sections['education'].append(raw)
        if re.search(r'\b\d+(?:\.\d+)?\s+years?\s+(?:of\s+)?(?:work\s+)?experience\b',raw,re.I) and not sections['experience']:
            sections['experience'].append(raw)
    skills = detect_skills(text)
    suggestions = []
    if 'Python' in skills: suggestions.append('Python Developer')
    if 'React' in skills or 'JavaScript' in skills: suggestions.append('Frontend Developer')
    if 'SQL' in skills and ('Pandas' in skills or 'Excel' in skills): suggestions.append('Data Analyst')
    if 'Machine Learning' in skills: suggestions.append('Machine Learning Engineer')
    return {
        'full_name': 'Not provided',
        'college': 'Not provided',
        'current_year': 'Not provided',
        'department': 'Not provided',
        'graduation_year': 'Not provided',
        'cgpa': 'Not provided',
        'email': 'Not provided',
        'phone': 'Not provided',
        'location': 'Not provided',
        'linkedin_url': 'Not provided',
        'github_url': 'Not provided',
        'portfolio_url': 'Not provided',
        'technical_skills': skills,
        'soft_skills': [],
        'skills': skills,
        'educational_qualifications': sections['education'],
        'education': sections['education'],
        'work_experience': sections['experience'],
        'internships': [],
        'experience': sections['experience'],
        'projects': sections['projects'],
        'certifications': sections['certifications'],
        'achievements': [],
        'summary': text.strip()[:600] or 'Not provided',
        'suggested_roles': suggestions,
        'provenance': 'Extracted text and explicit phrase matches; review before use'
    }
