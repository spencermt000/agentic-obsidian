from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .database import init_db
from .routers import blocks, edges, search, graph, folders, context, metadata, events, proposals, agent, embeddings, sessions

app = FastAPI(title="Nexus")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(blocks.router)
app.include_router(edges.router)
app.include_router(search.router)
app.include_router(graph.router)
app.include_router(folders.router)
app.include_router(context.router)
app.include_router(metadata.router)
app.include_router(events.router)
app.include_router(proposals.router)
app.include_router(agent.router)
app.include_router(embeddings.router)
app.include_router(sessions.router)


@app.on_event("startup")
def startup():
    init_db()
