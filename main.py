from grid_trading_bot import GridTradingBot
from config import *
import logging

def main():
    try:
        # 设置代理（如果需要）
        # 示例: proxy = "http://127.0.0.1:7890" 或 "socks5://127.0.0.1:1080"
        proxy = None  # 如果需要代理，在这里设置

        # 初始化机器人
        bot = GridTradingBot(
            api_key=API_KEY,
            api_secret=API_SECRET,
            symbol=SYMBOL,
            upper_price=UPPER_PRICE,
            lower_price=LOWER_PRICE,
            grid_number=GRID_NUMBER,
            quantity_per_grid=QUANTITY,
            proxy=proxy
        )
        
        # 运行前检查账户余额
        current_price = bot.get_current_price()
        if current_price:
            logging.info(f"当前 {SYMBOL} 价格: {current_price}")
        
        # 启动机器人
        bot.run()
        
    except Exception as e:
        logging.error(f"程序运行错误: {str(e)}")

if __name__ == "__main__":
    main()