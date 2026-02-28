class SmartGridStrategy:
    def __init__(self, predictor):
        self.predictor = predictor

    def calculate_grid_parameters(self, current_price, predicted_price):
        """
        基于当前价格和预测价格计算网格参数
        """
        # 计算价格区间
        price_range = abs(predicted_price - current_price)
        
        # 设置网格参数
        grid_params = {
            'upper_price': max(current_price, predicted_price) + (price_range * 0.1),
            'lower_price': min(current_price, predicted_price) - (price_range * 0.1),
            'grid_number': 10,  # 可以根据价格区间动态调整
            'quantity_per_grid': 0.01  # 每格交易数量，可以根据资金量调整
        }
        
        # 确保网格间距合理
        grid_interval = (grid_params['upper_price'] - grid_params['lower_price']) / grid_params['grid_number']
        if grid_interval < (current_price * 0.001):  # 如果网格间距小于0.1%
            grid_params['grid_number'] = 5  # 减少网格数量
            
        return grid_params 