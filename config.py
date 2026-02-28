import os
from dotenv import load_dotenv

load_dotenv()

# Gate.io API配置
API_KEY = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")

# 交易参数配置
SYMBOL = "ETH_USDT"  # 交易对
UPPER_PRICE = 4000  # 网格上限价格
LOWER_PRICE = 3500  # 网格下限价格
GRID_NUMBER = 10    # 网格数量
QUANTITY = 0.01     # 每格交易数量(ETH) 