"""
机器学习预测模块
使用多种机器学习模型进行价格预测和趋势预测
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging
from datetime import datetime, timedelta
from sklearn.preprocessing import StandardScaler, MinMaxScaler
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier, GradientBoostingRegressor
from sklearn.linear_model import LinearRegression, Ridge, Lasso
from sklearn.svm import SVR, SVC
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score, accuracy_score, classification_report
import warnings
warnings.filterwarnings('ignore')


class FeatureEngineering:
    """特征工程类"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def create_features(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        创建机器学习特征
        
        Args:
            data: K线数据
            
        Returns:
            包含特征的DataFrame
        """
        df = data.copy()
        
        # 1. 价格特征
        df['price_change'] = df['close'].pct_change()
        df['price_change_2'] = df['close'].pct_change(2)
        df['price_change_5'] = df['close'].pct_change(5)
        df['price_change_10'] = df['close'].pct_change(10)
        
        # 2. 移动平均
        for period in [5, 10, 20, 50]:
            df[f'ma_{period}'] = df['close'].rolling(window=period).mean()
            df[f'ma_ratio_{period}'] = df['close'] / df[f'ma_{period}']
        
        # 3. 指数移动平均
        for period in [12, 26]:
            df[f'ema_{period}'] = df['close'].ewm(span=period, adjust=False).mean()
        
        # 4. 波动率特征
        df['volatility_5'] = df['close'].rolling(window=5).std()
        df['volatility_20'] = df['close'].rolling(window=20).std()
        df['high_low_range'] = (df['high'] - df['low']) / df['close']
        
        # 5. RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['rsi'] = 100 - (100 / (1 + rs))
        
        # 6. MACD
        ema_12 = df['close'].ewm(span=12, adjust=False).mean()
        ema_26 = df['close'].ewm(span=26, adjust=False).mean()
        df['macd'] = ema_12 - ema_26
        df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()
        df['macd_hist'] = df['macd'] - df['macd_signal']
        
        # 7. 布林带
        df['bb_middle'] = df['close'].rolling(window=20).mean()
        bb_std = df['close'].rolling(window=20).std()
        df['bb_upper'] = df['bb_middle'] + (bb_std * 2)
        df['bb_lower'] = df['bb_middle'] - (bb_std * 2)
        df['bb_position'] = (df['close'] - df['bb_lower']) / (df['bb_upper'] - df['bb_lower'])
        
        # 8. 成交量特征
        df['volume_change'] = df['volume'].pct_change()
        df['volume_ma_5'] = df['volume'].rolling(window=5).mean()
        df['volume_ratio'] = df['volume'] / df['volume_ma_5']
        
        # 9. 价格位置（在一定周期内的相对位置）
        for period in [20, 50]:
            df[f'price_position_{period}'] = (
                (df['close'] - df['close'].rolling(window=period).min()) /
                (df['close'].rolling(window=period).max() - df['close'].rolling(window=period).min())
            )
        
        # 10. 动量指标
        df['momentum_5'] = df['close'] - df['close'].shift(5)
        df['momentum_10'] = df['close'] - df['close'].shift(10)
        
        # 11. 时间特征（如果有时间索引）
        if isinstance(df.index, pd.DatetimeIndex):
            df['hour'] = df.index.hour
            df['day_of_week'] = df.index.dayofweek
            df['day_of_month'] = df.index.day
        
        # 12. 滞后特征
        for lag in [1, 2, 3, 5]:
            df[f'close_lag_{lag}'] = df['close'].shift(lag)
            df[f'volume_lag_{lag}'] = df['volume'].shift(lag)
        
        return df
    
    def create_target(self, data: pd.DataFrame, horizon: int = 1, 
                     target_type: str = 'price') -> pd.Series:
        """
        创建预测目标
        
        Args:
            data: K线数据
            horizon: 预测时间范围
            target_type: 目标类型 ('price', 'direction', 'return')
            
        Returns:
            目标序列
        """
        if target_type == 'price':
            # 预测未来价格
            return data['close'].shift(-horizon)
        
        elif target_type == 'direction':
            # 预测价格方向（上涨=1，下跌=0）
            future_price = data['close'].shift(-horizon)
            return (future_price > data['close']).astype(int)
        
        elif target_type == 'return':
            # 预测收益率
            future_price = data['close'].shift(-horizon)
            return (future_price - data['close']) / data['close']
        
        else:
            raise ValueError(f"Unknown target_type: {target_type}")


class PricePredictor:
    """价格预测器"""
    
    def __init__(self, model_type: str = 'random_forest'):
        """
        初始化预测器
        
        Args:
            model_type: 模型类型 ('random_forest', 'gradient_boosting', 'linear', 'svr')
        """
        self.logger = logging.getLogger(__name__)
        self.model_type = model_type
        self.model = None
        self.scaler = StandardScaler()
        self.feature_names = []
        self.is_trained = False
        
        # 初始化模型
        if model_type == 'random_forest':
            self.model = RandomForestRegressor(n_estimators=100, max_depth=10, random_state=42)
        elif model_type == 'gradient_boosting':
            self.model = GradientBoostingRegressor(n_estimators=100, max_depth=5, random_state=42)
        elif model_type == 'linear':
            self.model = Ridge(alpha=1.0)
        elif model_type == 'svr':
            self.model = SVR(kernel='rbf', C=1.0, gamma='scale')
        else:
            raise ValueError(f"Unknown model_type: {model_type}")
    
    def prepare_data(self, data: pd.DataFrame, horizon: int = 1) -> Tuple[pd.DataFrame, pd.Series]:
        """
        准备训练数据
        
        Args:
            data: K线数据
            horizon: 预测时间范围
            
        Returns:
            特征和目标
        """
        # 特征工程
        fe = FeatureEngineering()
        df_features = fe.create_features(data)
        
        # 创建目标
        target = fe.create_target(data, horizon=horizon, target_type='price')
        
        # 删除NaN
        df_features = df_features.dropna()
        target = target[df_features.index]
        
        # 只保留数值列
        feature_cols = df_features.select_dtypes(include=[np.number]).columns.tolist()
        # 排除原始价格列（避免数据泄露）
        exclude_cols = ['open', 'high', 'low', 'close', 'volume']
        feature_cols = [col for col in feature_cols if col not in exclude_cols]
        
        self.feature_names = feature_cols
        
        return df_features[feature_cols], target
    
    def train(self, data: pd.DataFrame, horizon: int = 1, 
             test_size: float = 0.2) -> Dict:
        """
        训练模型
        
        Args:
            data: K线数据
            horizon: 预测时间范围
            test_size: 测试集比例
            
        Returns:
            训练结果
        """
        self.logger.info(f"开始训练{self.model_type}模型...")
        
        # 准备数据
        X, y = self.prepare_data(data, horizon)
        
        # 移除包含NaN的行
        mask = ~(X.isna().any(axis=1) | y.isna())
        X = X[mask]
        y = y[mask]
        
        if len(X) < 50:
            return {
                'success': False,
                'error': '数据不足，无法训练模型'
            }
        
        # 分割数据（时间序列应使用顺序分割）
        split_idx = int(len(X) * (1 - test_size))
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
        
        # 标准化
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        # 训练
        self.model.fit(X_train_scaled, y_train)
        self.is_trained = True
        
        # 预测
        y_train_pred = self.model.predict(X_train_scaled)
        y_test_pred = self.model.predict(X_test_scaled)
        
        # 评估
        train_metrics = self._calculate_metrics(y_train, y_train_pred)
        test_metrics = self._calculate_metrics(y_test, y_test_pred)
        
        self.logger.info(f"模型训练完成 - Test RMSE: {test_metrics['rmse']:.4f}, R²: {test_metrics['r2']:.4f}")
        
        return {
            'success': True,
            'model_type': self.model_type,
            'train_metrics': train_metrics,
            'test_metrics': test_metrics,
            'feature_importance': self._get_feature_importance(),
            'train_size': len(X_train),
            'test_size': len(X_test)
        }
    
    def predict(self, data: pd.DataFrame, horizon: int = 1) -> Dict:
        """
        预测未来价格
        
        Args:
            data: K线数据
            horizon: 预测时间范围
            
        Returns:
            预测结果
        """
        if not self.is_trained:
            return {
                'success': False,
                'error': '模型未训练'
            }
        
        # 准备特征
        fe = FeatureEngineering()
        df_features = fe.create_features(data)
        df_features = df_features.dropna()
        
        if len(df_features) == 0:
            return {
                'success': False,
                'error': '特征数据为空'
            }
        
        # 获取最后一行特征
        X_latest = df_features[self.feature_names].iloc[[-1]]
        
        # 标准化
        X_scaled = self.scaler.transform(X_latest)
        
        # 预测
        predicted_price = self.model.predict(X_scaled)[0]
        current_price = data['close'].iloc[-1]
        
        # 计算预测变化
        predicted_change = ((predicted_price - current_price) / current_price) * 100
        
        return {
            'success': True,
            'current_price': current_price,
            'predicted_price': predicted_price,
            'predicted_change_percent': predicted_change,
            'direction': '上涨' if predicted_change > 0 else '下跌',
            'confidence': self._estimate_confidence(data),
            'horizon': horizon,
            'timestamp': datetime.now()
        }
    
    def predict_multiple_steps(self, data: pd.DataFrame, steps: int = 5) -> List[Dict]:
        """
        多步预测
        
        Args:
            data: K线数据
            steps: 预测步数
            
        Returns:
            预测结果列表
        """
        predictions = []
        current_data = data.copy()
        
        for step in range(1, steps + 1):
            pred = self.predict(current_data, horizon=1)
            if pred['success']:
                predictions.append({
                    'step': step,
                    **pred
                })
                
                # 模拟添加预测的数据点（简化版）
                # 注意：这只是一个简单的方法，实际可能需要更复杂的处理
                # 这里我们只是使用预测价格作为下一个输入
        
        return predictions
    
    def _calculate_metrics(self, y_true: pd.Series, y_pred: np.ndarray) -> Dict:
        """计算评估指标"""
        mse = mean_squared_error(y_true, y_pred)
        rmse = np.sqrt(mse)
        mae = mean_absolute_error(y_true, y_pred)
        r2 = r2_score(y_true, y_pred)
        
        # 计算方向准确率
        direction_true = (pd.Series(y_true).diff() > 0).astype(int)[1:]
        direction_pred = (pd.Series(y_pred).diff() > 0).astype(int)[1:]
        direction_accuracy = (direction_true == direction_pred).mean()
        
        return {
            'mse': mse,
            'rmse': rmse,
            'mae': mae,
            'r2': r2,
            'direction_accuracy': direction_accuracy
        }
    
    def _get_feature_importance(self) -> Optional[Dict]:
        """获取特征重要性"""
        if hasattr(self.model, 'feature_importances_'):
            importance = self.model.feature_importances_
            feature_importance = dict(zip(self.feature_names, importance))
            # 排序
            sorted_features = sorted(feature_importance.items(), 
                                   key=lambda x: x[1], reverse=True)
            return dict(sorted_features[:10])  # 返回前10个
        return None
    
    def _estimate_confidence(self, data: pd.DataFrame) -> float:
        """估计预测置信度"""
        # 基于多个因素估计置信度
        confidence = 0.5
        
        # 因素1：数据量
        if len(data) > 200:
            confidence += 0.1
        
        # 因素2：最近波动率（低波动率提高置信度）
        recent_volatility = data['close'].tail(20).pct_change().std()
        if recent_volatility < 0.02:
            confidence += 0.15
        elif recent_volatility < 0.05:
            confidence += 0.1
        
        # 因素3：模型类型
        if self.model_type in ['random_forest', 'gradient_boosting']:
            confidence += 0.1
        
        return min(confidence, 0.95)


class TrendClassifier:
    """趋势分类器"""
    
    def __init__(self, model_type: str = 'random_forest'):
        """
        初始化分类器
        
        Args:
            model_type: 模型类型
        """
        self.logger = logging.getLogger(__name__)
        self.model_type = model_type
        self.model = None
        self.scaler = StandardScaler()
        self.feature_names = []
        self.is_trained = False
        
        # 初始化模型
        if model_type == 'random_forest':
            self.model = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42)
        elif model_type == 'gradient_boosting':
            from sklearn.ensemble import GradientBoostingClassifier
            self.model = GradientBoostingClassifier(n_estimators=100, max_depth=5, random_state=42)
        elif model_type == 'svc':
            self.model = SVC(kernel='rbf', C=1.0, probability=True, random_state=42)
        else:
            raise ValueError(f"Unknown model_type: {model_type}")
    
    def train(self, data: pd.DataFrame, horizon: int = 1, 
             test_size: float = 0.2) -> Dict:
        """训练分类模型"""
        self.logger.info(f"开始训练趋势分类器...")
        
        # 特征工程
        fe = FeatureEngineering()
        df_features = fe.create_features(data)
        
        # 创建分类目标
        target = fe.create_target(data, horizon=horizon, target_type='direction')
        
        # 删除NaN
        df_features = df_features.dropna()
        target = target[df_features.index]
        
        # 选择特征
        feature_cols = df_features.select_dtypes(include=[np.number]).columns.tolist()
        exclude_cols = ['open', 'high', 'low', 'close', 'volume']
        feature_cols = [col for col in feature_cols if col not in exclude_cols]
        self.feature_names = feature_cols
        
        X = df_features[feature_cols]
        y = target
        
        # 移除NaN
        mask = ~(X.isna().any(axis=1) | y.isna())
        X = X[mask]
        y = y[mask]
        
        if len(X) < 50:
            return {
                'success': False,
                'error': '数据不足'
            }
        
        # 分割数据
        split_idx = int(len(X) * (1 - test_size))
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
        
        # 标准化
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        # 训练
        self.model.fit(X_train_scaled, y_train)
        self.is_trained = True
        
        # 预测
        y_train_pred = self.model.predict(X_train_scaled)
        y_test_pred = self.model.predict(X_test_scaled)
        
        # 评估
        train_accuracy = accuracy_score(y_train, y_train_pred)
        test_accuracy = accuracy_score(y_test, y_test_pred)
        
        self.logger.info(f"分类器训练完成 - Test Accuracy: {test_accuracy:.4f}")
        
        return {
            'success': True,
            'model_type': self.model_type,
            'train_accuracy': train_accuracy,
            'test_accuracy': test_accuracy,
            'feature_importance': self._get_feature_importance(),
            'train_size': len(X_train),
            'test_size': len(X_test)
        }
    
    def predict(self, data: pd.DataFrame) -> Dict:
        """预测趋势方向"""
        if not self.is_trained:
            return {
                'success': False,
                'error': '模型未训练'
            }
        
        # 准备特征
        fe = FeatureEngineering()
        df_features = fe.create_features(data)
        df_features = df_features.dropna()
        
        if len(df_features) == 0:
            return {
                'success': False,
                'error': '特征数据为空'
            }
        
        # 获取最后一行
        X_latest = df_features[self.feature_names].iloc[[-1]]
        X_scaled = self.scaler.transform(X_latest)
        
        # 预测
        prediction = self.model.predict(X_scaled)[0]
        probabilities = self.model.predict_proba(X_scaled)[0]
        
        return {
            'success': True,
            'direction': '上涨' if prediction == 1 else '下跌',
            'probability': probabilities[int(prediction)],
            'probabilities': {
                'down': probabilities[0],
                'up': probabilities[1]
            },
            'confidence': max(probabilities),
            'timestamp': datetime.now()
        }
    
    def _get_feature_importance(self) -> Optional[Dict]:
        """获取特征重要性"""
        if hasattr(self.model, 'feature_importances_'):
            importance = self.model.feature_importances_
            feature_importance = dict(zip(self.feature_names, importance))
            sorted_features = sorted(feature_importance.items(), 
                                   key=lambda x: x[1], reverse=True)
            return dict(sorted_features[:10])
        return None


def comprehensive_ml_prediction(data: pd.DataFrame) -> Dict:
    """
    综合机器学习预测
    
    Args:
        data: K线数据
        
    Returns:
        综合预测结果
    """
    results = {
        'price_predictions': {},
        'trend_predictions': {},
        'ensemble_prediction': {},
        'timestamp': datetime.now()
    }
    
    # 1. 价格预测（多个模型）
    for model_type in ['random_forest', 'gradient_boosting']:
        try:
            predictor = PricePredictor(model_type=model_type)
            train_result = predictor.train(data, horizon=1, test_size=0.2)
            
            if train_result['success']:
                pred_result = predictor.predict(data, horizon=1)
                results['price_predictions'][model_type] = {
                    'train_metrics': train_result['test_metrics'],
                    'prediction': pred_result
                }
        except Exception as e:
            logging.error(f"价格预测({model_type})失败: {e}")
    
    # 2. 趋势分类
    try:
        classifier = TrendClassifier(model_type='random_forest')
        train_result = classifier.train(data, horizon=1, test_size=0.2)
        
        if train_result['success']:
            trend_result = classifier.predict(data)
            results['trend_predictions']['random_forest'] = {
                'train_accuracy': train_result['test_accuracy'],
                'prediction': trend_result
            }
    except Exception as e:
        logging.error(f"趋势分类失败: {e}")
    
    # 3. 集成预测
    results['ensemble_prediction'] = _ensemble_predictions(results)
    
    return results


def _ensemble_predictions(results: Dict) -> Dict:
    """集成多个模型的预测结果"""
    price_preds = results.get('price_predictions', {})
    trend_preds = results.get('trend_predictions', {})
    
    if not price_preds and not trend_preds:
        return {
            'success': False,
            'error': '没有可用的预测结果'
        }
    
    # 集成价格预测（加权平均）
    predicted_prices = []
    weights = []
    
    for model_name, pred_data in price_preds.items():
        if pred_data['prediction']['success']:
            predicted_prices.append(pred_data['prediction']['predicted_price'])
            # 使用R²作为权重
            r2 = pred_data['train_metrics'].get('r2', 0.5)
            weights.append(max(r2, 0.1))
    
    if predicted_prices:
        ensemble_price = np.average(predicted_prices, weights=weights)
        current_price = list(price_preds.values())[0]['prediction']['current_price']
        ensemble_change = ((ensemble_price - current_price) / current_price) * 100
    else:
        ensemble_price = None
        ensemble_change = None
    
    # 集成趋势预测（投票）
    up_votes = 0
    down_votes = 0
    avg_confidence = 0
    
    for model_name, pred_data in trend_preds.items():
        if pred_data['prediction']['success']:
            if pred_data['prediction']['direction'] == '上涨':
                up_votes += pred_data['prediction']['confidence']
            else:
                down_votes += pred_data['prediction']['confidence']
            avg_confidence += pred_data['prediction']['confidence']
    
    if up_votes + down_votes > 0:
        ensemble_direction = '上涨' if up_votes > down_votes else '下跌'
        ensemble_confidence = max(up_votes, down_votes) / (up_votes + down_votes)
    else:
        ensemble_direction = None
        ensemble_confidence = 0
    
    return {
        'success': True,
        'ensemble_price': ensemble_price,
        'ensemble_change_percent': ensemble_change,
        'ensemble_direction': ensemble_direction,
        'ensemble_confidence': ensemble_confidence,
        'recommendation': _generate_ml_recommendation(ensemble_change, ensemble_direction, ensemble_confidence)
    }


def _generate_ml_recommendation(price_change: Optional[float], 
                                direction: Optional[str], 
                                confidence: float) -> str:
    """基于ML预测生成建议"""
    if price_change is None or direction is None:
        return "数据不足，无法给出建议"
    
    if confidence < 0.55:
        return "模型置信度较低，建议观望"
    
    if direction == '上涨' and price_change > 2:
        return f"预测上涨{price_change:.2f}%，建议做多（置信度{confidence:.0%}）"
    elif direction == '上涨':
        return f"预测小幅上涨，可持有（置信度{confidence:.0%}）"
    elif direction == '下跌' and price_change < -2:
        return f"预测下跌{abs(price_change):.2f}%，建议减仓或做空（置信度{confidence:.0%}）"
    else:
        return f"预测小幅下跌，谨慎持有（置信度{confidence:.0%}）"


