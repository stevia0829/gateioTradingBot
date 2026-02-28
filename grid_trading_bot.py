import time
import math
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from gate_api import Configuration, ApiClient
from gate_api.api import SpotApi
from gate_api.models import Order
from gate_api.exceptions import ApiException
import logging
from collections import defaultdict
from datetime import datetime

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class GridTradingBot:
    def __init__(self, api_key, api_secret, symbol="ETH_USDT",
                 upper_price=2000, lower_price=1800, grid_number=10,
                 quantity_per_grid=0.01, max_position=1.0, stop_loss_pct=0.1,
                 volatility_adjust=True, min_profit_pct=0.002, proxy=None):
        """
        初始化网格交易机器人
        :param api_key: Gate.io API key
        :param api_secret: Gate.io API secret
        :param symbol: 交易对
        :param upper_price: 网格上限价格
        :param lower_price: 网格下限价格
        :param grid_number: 网格数量
        :param quantity_per_grid: 每个网格的交易数量
        :param max_position: 最大持仓量限制
        :param stop_loss_pct: 止损百分比
        :param volatility_adjust: 是否根据波动率调整网格
        :param min_profit_pct: 最小盈利百分比
        :param proxy: 代理设置，格式: "http://127.0.0.1:7890"
        """
        # 初始化API客户端，增加超时设置
        config = Configuration(key=api_key, secret=api_secret)
        # 尝试多个API域名
        config.host = "https://api.gateio.ws/api/v4"
        api_client = ApiClient(config)

        # 设置代理
        if proxy:
            api_client.rest_client.pool_manager.proxy = urllib3.ProxyManager(
                proxy,
                timeout=30,
                cert_reqs='CERT_NONE',
                assert_hostname=False
            )
            logger.info(f"使用代理: {proxy}")
        else:
            api_client.rest_client.pool_manager.connection_pool_kw['timeout'] = 30

        self.spot_api = SpotApi(api_client)

        self.symbol = symbol
        self.upper_price = upper_price
        self.lower_price = lower_price
        self.grid_number = grid_number
        self.quantity = quantity_per_grid
        self.max_position = max_position
        self.stop_loss_pct = stop_loss_pct
        self.volatility_adjust = volatility_adjust
        self.min_profit_pct = min_profit_pct

        # 计算网格间距
        self.grid_interval = (upper_price - lower_price) / grid_number

        # 存储网格订单 {price: order_id}
        self.grid_orders = {}
        self.buy_orders = {}
        self.sell_orders = {}

        # 持仓追踪
        self.current_position = 0.0
        self.avg_cost = 0.0

        # 性能统计
        self.stats = {
            'total_profit': 0.0,
            'total_trades': 0,
            'winning_trades': 0,
            'losing_trades': 0,
            'start_time': datetime.now(),
            'price_history': []
        }

        # 历史价格用于计算波动率
        self.price_history = []
        self.max_price_history = 100

    def get_current_price(self, max_retries=3):
        """获取当前市场价格"""
        for attempt in range(max_retries):
            try:
                tickers = self.spot_api.list_tickers(currency_pair=self.symbol)
                price = float(tickers[0].last)

                # 更新价格历史
                self.price_history.append(price)
                if len(self.price_history) > self.max_price_history:
                    self.price_history.pop(0)

                return price
            except (ApiException, ConnectionError, TimeoutError) as e:
                logger.warning(f"获取价格失败 (尝试 {attempt + 1}/{max_retries}): {str(e)}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)  # 指数退避：2秒、4秒
                else:
                    logger.error(f"获取价格失败，已达最大重试次数")
                    return None

    def calculate_volatility(self):
        """计算价格波动率"""
        if len(self.price_history) < 20:
            return 0.02  # 默认2%波动率

        returns = []
        for i in range(1, len(self.price_history)):
            ret = (self.price_history[i] - self.price_history[i-1]) / self.price_history[i-1]
            returns.append(ret)

        # 计算标准差作为波动率
        mean = sum(returns) / len(returns)
        variance = sum((x - mean) ** 2 for x in returns) / len(returns)
        volatility = math.sqrt(variance)

        return volatility

    def adjust_grid_parameters(self, current_price):
        """根据市场波动率动态调整网格参数"""
        if not self.volatility_adjust:
            return

        volatility = self.calculate_volatility()

        # 根据波动率调整网格间距
        base_range = self.upper_price - self.lower_price
        volatility_multiplier = max(0.5, min(2.0, volatility / 0.02))

        adjusted_range = base_range * volatility_multiplier

        # 重新计算上下限
        self.lower_price = current_price - adjusted_range / 2
        self.upper_price = current_price + adjusted_range / 2
        self.grid_interval = adjusted_range / self.grid_number

        logger.info(f"调整网格参数: 波动率={volatility:.4f}, 区间=[{self.lower_price:.2f}, {self.upper_price:.2f}]")

    def check_stop_loss(self, current_price):
        """检查止损条件"""
        if self.current_position == 0 or self.avg_cost == 0:
            return False

        # 计算当前浮动盈亏
        unrealized_pnl = (current_price - self.avg_cost) / self.avg_cost

        if unrealized_pnl < -self.stop_loss_pct:
            logger.warning(f"触发止损: 当前价格={current_price}, 平均成本={self.avg_cost}, 亏损={unrealized_pnl:.2%}")
            return True

        return False

    def check_position_limit(self, side):
        """检查仓位限制"""
        if side == 'buy':
            return self.current_position < self.max_position
        elif side == 'sell':
            return self.current_position > 0
        return False

    def create_grid_orders(self):
        """创建网格订单"""
        try:
            current_price = self.get_current_price()
            if not current_price:
                return False

            # 清除现有订单
            self.cancel_all_orders()

            # 创建买单和卖单
            for i in range(self.grid_number + 1):
                grid_price = self.lower_price + i * self.grid_interval
                
                # 创建买单
                if grid_price < current_price:
                    buy_order = Order(
                        currency_pair=self.symbol,
                        side='buy',
                        amount=str(self.quantity),
                        price=str(grid_price),
                        account='spot',
                        time_in_force='gtc'
                    )
                    order_result = self.spot_api.create_order(buy_order)
                    self.grid_orders.append(order_result)
                    logger.info(f"创建买单: 价格={grid_price}, 数量={self.quantity}")

                # 创建卖单
                if grid_price > current_price:
                    sell_order = Order(
                        currency_pair=self.symbol,
                        side='sell',
                        amount=str(self.quantity),
                        price=str(grid_price),
                        account='spot',
                        time_in_force='gtc'
                    )
                    order_result = self.spot_api.create_order(sell_order)
                    self.grid_orders.append(order_result)
                    logger.info(f"创建卖单: 价格={grid_price}, 数量={self.quantity}")

            return True
        except ApiException as e:
            logger.error(f"创建网格订单失败: {str(e)}")
            return False

    def cancel_all_orders(self):
        """取消所有订单"""
        try:
            self.spot_api.cancel_orders(currency_pair=self.symbol)
            self.grid_orders = []
            logger.info("已取消所有订单")
        except ApiException as e:
            logger.error(f"取消订单失败: {str(e)}")

    def check_and_update_orders(self):
        """检查订单状态并更新网格"""
        try:
            # 获取已完成的订单
            completed_orders = []
            for order in self.grid_orders:
                order_details = self.spot_api.get_order(order.id, self.symbol)
                if order_details.status == 'closed':
                    completed_orders.append(order)
                    logger.info(f"订单完成: ID={order.id}, 价格={order_details.price}")

            # 移除已完成的订单
            for order in completed_orders:
                self.grid_orders.remove(order)

            # 如果有订单完成，重新创建网格
            if completed_orders:
                self.create_grid_orders()

        except ApiException as e:
            logger.error(f"检查订单状态失败: {str(e)}")

    def run(self):
        """运行网格交易机器人"""
        logger.info("启动网格交易机器人...")
        
        # 创建初始网格
        if not self.create_grid_orders():
            logger.error("创建初始网格失败")
            return

        # 持续监控和更新网格
        while True:
            try:
                self.check_and_update_orders()
                time.sleep(10)  # 每10秒检查一次
            except Exception as e:
                logger.error(f"运行出错: {str(e)}")
                time.sleep(60)  # 出错后等待1分钟再继续 