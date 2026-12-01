from fastapi import FastAPI

app = FastAPI(title="Regional Insights Copilot")

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}