from data_analysis import ETHPredictor
from grid_strategy import SmartGridStrategy
from grid_trading_bot import GridTradingBot
from config import API_KEY, API_SECRET

# 初始化预测器
predictor = ETHPredictor(API_KEY, API_SECRET)

# 获取历史数据
df = predictor.get_historical_data(days=30)

# 获取当前价格
current_price = float(df['close'].iloc[-1])

# 预测下一个时间段价格
predicted_price = predictor.predict_next_price(df)

# 初始化智能网格策略
strategy = SmartGridStrategy(predictor)

# 计算网格参数
grid_params = strategy.calculate_grid_parameters(current_price, predicted_price)

# 使用这些参数初始化网格交易机器人
bot = GridTradingBot(
    api_key=API_KEY,
    api_secret=API_SECRET,
    symbol="ETH_USDT",
    upper_price=grid_params['upper_price'],
    lower_price=grid_params['lower_price'],
    grid_number=grid_params['grid_number'],
    quantity_per_grid=grid_params['quantity_per_grid']
) 