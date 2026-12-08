import uvicorn


if __name__ == "__main__":
    print("Open http://127.0.0.1:8000/docs for Meeting Mate API documentation.")
    uvicorn.run("app.api:app", host="127.0.0.1", port=8000, reload=False)