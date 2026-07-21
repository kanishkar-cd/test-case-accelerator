from fastapi import FastAPI, HTTPException

app = FastAPI()

@app.get("/users/{user_id}")
def get_user(user_id: int):
    if user_id <= 0:
        raise HTTPException(status_code=400, detail="Invalid user ID")
    return {"user_id": user_id, "name": "Alice", "role": "admin"}

@app.post("/users")
def create_user(data: dict):
    if "name" not in data:
        raise HTTPException(status_code=422, detail="Missing name")
    return {"id": 100, "name": data["name"]}
