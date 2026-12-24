import os, glob, base64
from dotenv import load_dotenv; load_dotenv('.env')
from services.llm_client import DeepSeekClient
c = DeepSeekClient(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL"))
img = glob.glob('uploads/**/sym_*.png', recursive=True)[0]
b64 = base64.b64encode(open(img,'rb').read()).decode()
r = c._call_deepseek_vision(b64, "image/png", "这张图里有什么？一句话描述")
print("回复:", str(r)[:150])
