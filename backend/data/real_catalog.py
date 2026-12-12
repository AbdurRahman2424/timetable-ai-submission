"""Real BSCS data extracted from the Bahria University MoM 45th ACM roadmap
and the Fall-2024 .. Fall-2026 registered-course records supplied by the department.

This is the source of truth for course codes, titles, credit hours and the
teacher names that actually teach them.  The faculty roster is the department's
38-person list, with each teacher's courses from the registration records.
"""

from __future__ import annotations

# (code, title, credit_hours, type, semester, area, elective)
# semester None = offered across semesters / catalogue-only course.
COURSES: list[tuple[str, str, int, str, int | None, str, bool]] = [
    # ---- Semester 1 ----------------------------------------------------
    ("GSC 114", "Applied Physics", 2, "theory", 1, "MATH", False),
    ("GSL 113", "Applied Physics Lab", 1, "lab", 1, "MATH", False),
    ("CSC 114", "Introduction to Information & Communication Technology", 2, "theory", 1, "GEN", False),
    ("CSL 114", "Introduction to ICT Lab", 1, "lab", 1, "GEN", False),
    ("CSC 113", "Computer Programming", 3, "theory", 1, "SE", False),
    ("CSL 113", "Computer Programming Lab", 1, "lab", 1, "SE", False),
    ("GSC 221", "Discrete Mathematics", 3, "theory", 1, "MATH", False),
    ("ISL 101", "Islamic Studies/Ethics", 2, "theory", 1, "HUM", False),
    ("CSC 308", "Professional Practices & Ethics", 2, "theory", 1, "HUM", False),
    ("ISL 107", "Tajweed", 1, "theory", 1, "HUM", False),
    # ---- Semester 2 ----------------------------------------------------
    ("GSC 122", "Probability and Statistics", 3, "theory", 2, "MATH", False),
    ("CSC 210", "Object Oriented Programming", 3, "theory", 2, "SE", False),
    ("CSL 210", "Object Oriented Programming Lab", 1, "lab", 2, "SE", False),
    ("CEN 122", "Digital Design", 2, "theory", 2, "ARCH", False),
    ("CEL 122", "Digital Design Lab", 1, "lab", 2, "ARCH", False),
    ("GSC 110", "Applied Calculus and Analytical Geometry", 3, "theory", 2, "MATH", False),
    ("ENG 101", "Functional English", 3, "theory", 2, "HUM", False),
    ("PAK 103", "Pakistan Studies & Global Perspective", 2, "theory", 2, "HUM", False),
    ("ISL 108", "Understanding Quran-I", 1, "theory", 2, "HUM", False),
    # ---- Semester 3 ----------------------------------------------------
    ("HSS 219", "Civic and Community Engagement", 2, "theory", 3, "HUM", False),
    ("GSC 121", "Linear Algebra", 3, "theory", 3, "MATH", False),
    ("GSC 211", "Multivariable Calculus", 3, "theory", 3, "MATH", False),
    ("CEN 223", "Computer Communication & Networks", 3, "theory", 3, "NET", False),
    ("CEL 223", "Computer Communication & Networks Lab", 1, "lab", 3, "NET", False),
    ("CSC 221", "Data Structure & Algorithm", 3, "theory", 3, "DS", False),
    ("CSL 221", "Data Structure & Algorithm Lab", 1, "lab", 3, "DS", False),
    ("ENG 134", "Communication Skills", 2, "theory", 3, "HUM", False),
    ("ISL 109", "Understanding Quran-II", 1, "theory", 3, "HUM", False),
    # ---- Semester 4 ----------------------------------------------------
    ("BES 103", "Critical Thinking", 3, "theory", 4, "HUM", True),  # social-science elective
    ("CEN 323", "Computer Organization and Assembly Language", 2, "theory", 4, "ARCH", False),
    ("CEL 323", "Computer Organization & Assembly Language Lab", 1, "lab", 4, "ARCH", False),
    ("ENG 123", "Expository Writing", 3, "theory", 4, "HUM", False),
    ("CSC 220", "Database Management Systems", 3, "theory", 4, "DS", False),
    ("CSL 220", "Database Management Systems Lab", 1, "lab", 4, "DS", False),
    ("HSS 423", "Entrepreneurship", 2, "theory", 4, "HUM", False),
    ("SEN 220", "Software Engineering", 3, "theory", 4, "SE", False),
    ("ISL 110", "Understanding Quran-III", 1, "theory", 4, "HUM", False),
    # ---- Semester 5 ----------------------------------------------------
    ("CSC 320", "Operating Systems", 3, "theory", 5, "OS", False),
    ("CSL 320", "Operating Systems Lab", 1, "lab", 5, "OS", False),
    ("CSC 315", "Theory of Automata", 3, "theory", 5, "CS", False),
    ("CSC 321", "Design and Analysis of Algorithms", 3, "theory", 5, "DS", False),
    ("CSC 327", "Computer Architecture", 2, "theory", 5, "ARCH", False),
    ("CSL 327", "Computer Architecture Lab", 1, "lab", 5, "ARCH", False),
    ("CSC 412", "Artificial Intelligence", 3, "theory", 5, "AI", False),
    ("CSL 411", "Artificial Intelligence Lab", 1, "lab", 5, "AI", False),
    ("ISL 111", "Understanding Quran-IV", 1, "theory", 5, "HUM", False),
    # ---- Semester 6 ----------------------------------------------------
    ("CSC 323", "Compiler Construction", 2, "theory", 6, "CS", False),
    ("CSL 323", "Compiler Construction Lab", 1, "lab", 6, "CS", False),
    ("AIC 301", "Machine Learning", 2, "theory", 6, "AI", True),
    ("AIL 301", "Machine Learning Lab", 1, "lab", 6, "AI", True),
    ("CSC 444", "Computer Graphics", 2, "theory", 6, "SE", True),
    ("CSL 444", "Computer Graphics Lab", 1, "lab", 6, "SE", True),
    ("CSC 452", "Data Mining", 3, "theory", 6, "DS", True),
    ("SEN 321", "Human Computer Interaction", 2, "theory", 6, "SE", False),
    ("SEN 320", "Human Computer Interaction Lab", 1, "lab", 6, "SE", False),
    ("ISL 112", "Understanding Quran-V", 1, "theory", 6, "HUM", False),
    # ---- Semester 7 ----------------------------------------------------
    ("FYP 400", "Final Year Project", 3, "theory", 7, "CS", False),
    ("CSC 470", "Advanced Databases", 2, "theory", 7, "DS", False),
    ("CSL 470", "Advanced Databases Lab", 1, "lab", 7, "DS", False),
    ("MKT 110", "Principles of Marketing", 3, "theory", 7, "HUM", True),
    ("SEN 310", "Web Engineering", 2, "theory", 7, "SE", True),
    ("SEL 310", "Web Engineering Lab", 1, "lab", 7, "SE", True),
    ("CSC 341", "Mobile Application Development", 2, "theory", 7, "SE", True),
    ("CSL 341", "Mobile Application Development Lab", 1, "lab", 7, "SE", True),
    ("ISL 113", "Seerah-I", 1, "theory", 7, "HUM", False),
    # ---- Semester 8 ----------------------------------------------------
    ("CSC 407", "Information Security", 3, "theory", 8, "SEC", False),
    ("AIC 302", "Parallel & Distributed Computing", 2, "theory", 8, "CS", False),
    ("AIL 302", "Parallel & Distributed Computing Lab", 1, "lab", 8, "CS", False),
    ("CEN 444", "Digital Image Processing", 2, "theory", 8, "AI", True),
    ("CEL 444", "Digital Image Processing Lab", 1, "lab", 8, "AI", True),
    ("CSC 404", "Blockchain Technologies", 3, "theory", 8, "SEC", True),
    ("ISL 114", "Seerah-II", 0, "theory", 8, "HUM", False),
    # ---- Additional computing-core / CS-core entries from the course list
    ("CSC 325", "Artificial Intelligence ( Computing Core )", 3, "theory", None, "AI", False),
    ("CSL 325", "Artificial Intelligence Lab", 1, "lab", None, "AI", False),
    ("CSC 468", "Advanced Databases ( CS Core )", 2, "theory", None, "DS", False),
    ("CSL 468", "Advanced Databases Lab", 1, "lab", None, "DS", False),
    # ---- Domain electives (21 credit hours list + full catalogue) -------
    ("CSC 521", "Advanced Design and Analysis of Algorithm", 3, "theory", None, "DS", True),
    ("CEN 451", "Data Encryption and Security", 3, "theory", None, "SEC", True),
    ("CSC 454", "Data Warehousing", 3, "theory", None, "DS", True),
    ("CSC 490", "Introduction to Cloud Computing", 3, "theory", None, "SE", True),
    ("SEN 455", "Knowledge Based Management System", 3, "theory", None, "AI", True),
    ("CSC 458", "Management Information System", 3, "theory", None, "SE", True),
    ("CSC 441", "Natural Language Processing", 3, "theory", None, "AI", True),
    ("CSC 449", "Neural Networks & Fuzzy Logic", 3, "theory", None, "AI", True),
    ("SEN 422", "Semantic Computing", 3, "theory", None, "AI", True),
    ("SEN 458", "Software Requirement Engineering", 3, "theory", None, "SE", True),
    ("CSC 451", "Theory of Programming Languages", 3, "theory", None, "CS", True),
    ("SEN 456", "Usability Engineering", 3, "theory", None, "SE", True),
    ("CSC 489", "Ubiquitous Computing", 3, "theory", None, "NET", True),
    ("SEN 410", "Software Project Management", 3, "theory", None, "SE", True),
    ("SEN 420", "Software Quality Assurance", 3, "theory", None, "SE", True),
    ("SEN 447", "Software Testing", 3, "theory", None, "SE", True),
    ("ITC 411", "Cyber Security", 3, "theory", None, "SEC", True),
    ("CSC 464", "Computer Vision", 3, "theory", None, "AI", True),
    ("CSC 448", "Introduction to Bioinformatics", 3, "theory", None, "AI", True),
    ("CEN 449", "Internet of Things", 3, "theory", None, "NET", True),
    ("CSC 488", "Big Data Analytics", 2, "theory", None, "DS", True),
    ("CSL 488", "Big Data Analytics Lab", 1, "lab", None, "DS", True),
    ("CSC 484", "Content Management", 2, "theory", None, "SE", True),
    ("CSL 484", "Content Management Lab", 1, "lab", None, "SE", True),
    ("CSC 319", "Game Development and Design", 2, "theory", None, "SE", True),
    ("CSL 319", "Game Development and Design Lab", 1, "lab", None, "SE", True),
    ("CSC 466", "Introduction to Biometrics", 2, "theory", None, "AI", True),
    ("CSL 466", "Introduction to Biometrics Lab", 1, "lab", None, "AI", True),
    ("CSC 487", "Introduction to Data Science", 2, "theory", None, "DS", True),
    ("CSL 487", "Introduction to Data Science Lab", 1, "lab", None, "DS", True),
    ("SEN 493", "Multimedia Systems", 2, "theory", None, "SE", True),
    ("SEL 493", "Multimedia Systems Lab", 1, "lab", None, "SE", True),
    ("CEN 458", "Robotics", 2, "theory", None, "CS", True),
    ("CEL 458", "Robotics Lab", 1, "lab", None, "CS", True),
    ("SEN 448", "Software Application for Mobile Device", 2, "theory", None, "SE", True),
    ("SEL 448", "Software Application for Mobile Device Lab", 1, "lab", None, "SE", True),
    ("SEN 457", "Software Design and Architecture", 2, "theory", None, "SE", True),
    ("SEL 457", "Software Design and Architecture Lab", 1, "lab", None, "SE", True),
    ("CSC 313", "Visual Programming", 2, "theory", None, "SE", True),
    ("CSL 313", "Visual Programming Lab", 1, "lab", None, "SE", True),
    ("AIC 401", "Deep Learning", 2, "theory", None, "AI", True),
    ("AIL 401", "Deep Learning Lab", 1, "lab", None, "AI", True),
    ("CSC 400", "Quantum Computing", 2, "theory", None, "CS", True),
    ("CSL 400", "Quantum Computing Lab", 1, "lab", None, "CS", True),
    # ---- Mathematics / supporting / elective supporting / general education
    ("ENG 320", "Technical Writing and Presentation Skills", 3, "theory", None, "HUM", False),
    ("PAK 101", "Pakistan Studies", 2, "theory", None, "HUM", False),
    ("HSS 217", "Introduction to Sociology", 2, "theory", None, "HUM", False),
    ("HSS 107", "Introduction to Psychology", 3, "theory", None, "HUM", True),
    ("HSS 115", "Introduction to Media Studies", 3, "theory", None, "HUM", True),
    ("FIN 201", "Fundamentals of Finance", 3, "theory", None, "HUM", True),
    ("MGT 111", "Principles of Management", 3, "theory", None, "HUM", True),
    ("MGT 242", "Organizational Theory and Behavior", 3, "theory", None, "HUM", True),
]

# (display name, email, [course codes observed in the registration records])
# The full faculty roster supplied by the department (38 people), with the
# courses each teacher actually teaches.  Teachers that share a course are
# listed in priority order (the first one is the canonical teacher).
TEACHERS: list[tuple[str, str, list[str]]] = [
    ("DR. TEACHER T01", "", ["CSC 327"]),
    ("DR. TEACHER T02", "", ["GSC 114", "GSL 113"]),
    ("DR. TEACHER T03", "", ["GSC 110", "GSC 121"]),
    ("DR. TEACHER T04", "", ["CSC 412"]),
    ("DR. TEACHER T05", "", ["FYP 400"]),
    ("DR. TEACHER T06", "", ["CSC 487", "AIC 301"]),
    ("DR. TEACHER T07", "", ["HSS 423"]),
    ("DR. TEACHER T08", "", ["AIC 401"]),
    ("DR. TEACHER T09", "", ["CSC 490", "CSC 407"]),
    ("DR. TEACHER T10", "", ["MGT 242"]),
    ("DR. TEACHER T11", "", ["GSC 221", "GSC 122"]),
    ("MR. TEACHER T12", "", ["BES 103"]),
    ("MR. TEACHER T13", "", ["CEN 223"]),
    ("MR. TEACHER T14", "", ["ISL 101"]),
    ("MR. TEACHER T15", "",
     ["CSC 114", "CSL 114", "CSC 113", "AIL 301"]),
    ("MR. TEACHER T16", "", ["CSC 220", "CSL 220", "CSC 315"]),
    ("MR. TEACHER T17", "", ["CSC 320", "CSL 320", "SEN 320", "CSC 452"]),
    ("MR. TEACHER T18", "",
     ["CSC 114", "CSL 114", "CSC 210", "CSL 210"]),
    ("MR. TEACHER T19", "", ["CSC 315"]),
    ("MR. TEACHER T20", "", ["CSC 488", "CSC 464"]),
    ("MR. TEACHER T21", "", ["GSC 114"]),
    ("MR. TEACHER T22", "", ["AIC 301"]),
    ("MR. TEACHER T23", "", ["PAK 103"]),
    ("MR. TEACHER T24", "", ["CEL 223", "CEN 323", "CEL 323"]),
    ("MS. TEACHER T25", "", ["ENG 134", "ENG 123"]),
    ("MS. TEACHER T26", "", ["SEN 220", "CSL 488"]),
    ("MS. TEACHER T27", "", ["HSS 219"]),
    ("MS. TEACHER T28", "", ["CSC 113", "CSL 113", "AIL 401"]),
    ("MS. TEACHER T29", "", ["CEN 122", "CEL 122", "CSL 327"]),
    ("MS. TEACHER T30", "", ["CSC 470", "CSL 470"]),
    ("MS. TEACHER T31", "", ["CSL 411", "CSC 323", "CSL 323"]),
    ("MS. TEACHER T32", "", ["ENG 101"]),
    ("MS. TEACHER T33", "",
     ["CSC 320", "CSL 320", "CSC 341", "CSL 341"]),
    ("MS. TEACHER T34", "", ["MKT 110"]),
    ("MS. TEACHER T35", "", ["ENG 101", "ENG 134"]),
    ("MS. TEACHER T36", "", ["CSC 321", "SEN 321"]),
    ("MS. TEACHER T37", "", ["CSL 487", "AIL 301", "SEN 320", "SEL 320"]),
    ("MS. TEACHER T38", "", ["CSC 221", "CSL 221"]),
    # Additional department faculty named as resource persons in the Fall 2026
    # timetable sheet (mainly lab instructors). Added so the 16-section load
    # has enough qualified cover in ARCH/NET/AI/DS/SE/CS.
    ("MS. TEACHER T39", "", ["CEN 323", "CEL 323"]),
    ("DR. TEACHER T40", "", ["CEN 122", "CEL 122"]),
    ("MR. TEACHER T41", "", ["CSL 487", "AIL 301"]),
    ("MS. TEACHER T42", "", ["CSL 488"]),
    ("MR. TEACHER T43", "", ["SEN 320"]),
    ("MS. TEACHER T44", "", ["CSC 323", "CSL 323"]),
]

# Codes above that are not in the roadmap catalogue (COURSES) are ignored by
# the generator: ESC 499, GSC 103, GSC 104 and SEL 320.

# Canonical teacher for a course code, from the registration records.
TEACHER_OF: dict[str, str] = {}
for _name, _email, _codes in TEACHERS:
    for _code in _codes:
        TEACHER_OF.setdefault(_code, _name)

# Courses offered to each semester's sections in the revised BSCS roadmap.
SEMESTER_COURSES: dict[int, list[str]] = {
    1: ["GSC 114", "GSL 113", "CSC 114", "CSL 114", "CSC 113", "CSL 113",
        "GSC 221", "ISL 101", "CSC 308", "ISL 107"],
    2: ["GSC 122", "CSC 210", "CSL 210", "CEN 122", "CEL 122", "GSC 110",
        "ENG 101", "PAK 103", "ISL 108"],
    3: ["HSS 219", "GSC 121", "GSC 211", "CEN 223", "CEL 223", "CSC 221", "CSL 221", "ENG 134", "ISL 109"],
    4: ["BES 103", "CEN 323", "CEL 323", "ENG 123", "CSC 220", "CSL 220", "HSS 423", "SEN 220", "ISL 110"],
    5: ["CSC 320", "CSL 320", "CSC 315", "CSC 321", "CSC 327", "CSL 327", "CSC 412", "CSL 411", "ISL 111"],
    6: ["CSC 323", "CSL 323", "AIC 301", "AIL 301", "CSC 444", "CSL 444", "CSC 452", "SEN 321", "SEN 320", "ISL 112"],
    7: ["FYP 400", "CSC 470", "CSL 470", "MKT 110", "SEN 310", "SEL 310", "CSC 341", "CSL 341", "ISL 113"],
    8: ["CSC 407", "AIC 302", "AIL 302", "CEN 444", "CEL 444", "CSC 404", "ISL 114"],
}
