import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from gate_api import Configuration, ApiClient
from gate_api.api import SpotApi
from datetime import datetime, timedelta
from sklearn.preprocessing import MinMaxScaler

class LSTM(nn.Module):
    def __init__(self, input_size=1, hidden_size=50, num_layers=2):
        super().__init__()
        self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
        self.linear = nn.Linear(hidden_size, 1)
    
    def forward(self, x):
        lstm_out, _ = self.lstm(x)
        predictions = self.linear(lstm_out[:, -1, :])
        return predictions

class ETHPredictor:
    def __init__(self, api_key, api_secret):
        config = Configuration(key=api_key, secret=api_secret)
        self.spot_api = SpotApi(ApiClient(config))
        self.symbol = "ETH_USDT"
        self.scaler = MinMaxScaler()
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        
    def get_historical_data(self, days=30):
        """获取历史K线数据"""
        try:
            end_time = int(datetime.now().timestamp())
            start_time = end_time - (days * 24 * 3600)
            
            candlesticks = self.spot_api.list_candlesticks(
                self.symbol,
                interval='4h',
                _from=start_time,
                to=end_time
            )
            
            df = pd.DataFrame(candlesticks, columns=['timestamp', 'open', 'close', 'high', 'low', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
            df.set_index('timestamp', inplace=True)
            df = df.astype(float)
            
            return df
            
        except Exception as e:
            print(f"获取历史数据失败: {e}")
            return None

    def prepare_data(self, df, lookback=6):
        """准备LSTM模型数据"""
        data = df['close'].values.reshape(-1, 1)
        scaled_data = self.scaler.fit_transform(data)
        
        X, y = [], []
        for i in range(len(scaled_data) - lookback):
            X.append(scaled_data[i:i+lookback])
            y.append(scaled_data[i+lookback])
            
        X = torch.FloatTensor(X).to(self.device)
        y = torch.FloatTensor(y).to(self.device)
        return X, y

    def predict_next_price(self, df, lookback=6):
        """预测下一个时间段的价格"""
        X, y = self.prepare_data(df, lookback)
        
        model = LSTM().to(self.device)
        criterion = nn.MSELoss()
        optimizer = torch.optim.Adam(model.parameters())
        
        # 训练模型
        model.train()
        for epoch in range(50):
            optimizer.zero_grad()
            y_pred = model(X)
            loss = criterion(y_pred, y)
            loss.backward()
            optimizer.step()
        
        # 预测
        model.eval()
        with torch.no_grad():
            last_sequence = df['close'].values[-lookback:].reshape(-1, 1)
            last_sequence = self.scaler.transform(last_sequence)
            last_sequence = torch.FloatTensor(last_sequence).unsqueeze(0).to(self.device)
            next_price = model(last_sequence)
            next_price = next_price.cpu().numpy()
            
        return self.scaler.inverse_transform(next_price)[0][0] 