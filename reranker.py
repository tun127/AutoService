# Deploy separately on an internal inference host.
import os
from fastapi import FastAPI
from pydantic import BaseModel,Field
from sentence_transformers import CrossEncoder
app=FastAPI(docs_url=None,redoc_url=None)
model=CrossEncoder(os.environ['CROSS_ENCODER_PATH'],local_files_only=True,trust_remote_code=False)
class Batch(BaseModel):
    query:str=Field(max_length=4096)
    texts:list[str]=Field(min_length=1,max_length=20)
@app.post('/rerank')
def rerank(x:Batch):
    scores=model.predict([(x.query,t) for t in x.texts],batch_size=8)
    return [dict(index=i,score=float(s)) for i,s in enumerate(scores)]

