CATEGORIES = (
    "Electrical",
    "Plumbing & Water",
    "Furniture & Fixtures",
    "Building & Infrastructure",
    "Internet & Wi-Fi",
    "Computer & Lab Equipment",
    "Classroom & Projector",
    "Hostel & Mess",
    "Cleanliness & Washrooms",
    "Transport & Parking",
    "Safety & Security",
    "Academic & Timetable",
    "Other",
)

DEPARTMENTS = (
    "Maintenance",
    "IT Services",
    "Transport",
    "Hostel (Warden)",
    "Security",
    "Housekeeping",
    "Academics (HOD)",
    "Administration",
)

STUDENT_DEPARTMENTS = (
    "Computer Software Engineering",
    "Computer Science",
    "Telecommunication",
    "Electric Engineering",
    "Civic Engineering",
    "NSH",
    "Artifical Intelligent",
)

CATEGORY_DEPARTMENT_MAPPING = {
    "Electrical": "Maintenance",
    "Plumbing & Water": "Maintenance",
    "Furniture & Fixtures": "Maintenance",
    "Building & Infrastructure": "Maintenance",
    "Internet & Wi-Fi": "IT Services",
    "Computer & Lab Equipment": "IT Services",
    "Classroom & Projector": "IT Services",
    "Hostel & Mess": "Hostel (Warden)",
    "Cleanliness & Washrooms": "Housekeeping",
    "Transport & Parking": "Transport",
    "Safety & Security": "Security",
    "Academic & Timetable": "Academics (HOD)",
    "Other": "Administration",
}

LEGACY_CATEGORY_MAPPING = {
    "IT_Network": "Internet & Wi-Fi",
    "Electrical": "Electrical",
    "Plumbing_Water": "Plumbing & Water",
    "Classroom_Equipment": "Classroom & Projector",
    "Facilities_Infrastructure": "Building & Infrastructure",
    "Cleanliness_Sanitation": "Cleanliness & Washrooms",
    "Safety_Security": "Safety & Security",
    "Transport": "Transport & Parking",
}

LEGACY_DEPARTMENT_MAPPING = {
    "Student Affairs": "Administration",
}
