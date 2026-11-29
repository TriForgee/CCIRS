from fastapi import FastAPI

from app.schemas import ComplaintCreate

app = FastAPI()

@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.post("/complaints")
def create_complaint(complaint: ComplaintCreate):
    # Here you would typically save the complaint to a database
    return {"message": "Complaint created successfully",
            "complaint": complaint
            }