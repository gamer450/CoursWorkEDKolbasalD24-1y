from fastapi import FastAPI

app = FastAPI(title="Logistics Data Access Time")

@app.get("/")
def root():
    return {"status": "ok", "message": "Система измерения времени доступа"}