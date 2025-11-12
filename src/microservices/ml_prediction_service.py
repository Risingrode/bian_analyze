"""
机器学习预测微服务
使用深度学习模型进行价格预测、趋势分析和异常检测
"""

import asyncio
import numpy as np
import pandas as pd
import logging
import json
import time
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from abc import ABC, abstractmethod
import redis.asyncio as redis
import tensorflow as tf
from tensorflow import keras
from sklearn.preprocessing import StandardScaler, MinMaxScaler
from sklearn.ensemble import IsolationForest
import joblib

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


@dataclass
class PredictionRequest:
    """预测请求"""
    symbol: str
    model_type: str  # price, trend, anomaly, volatility
    timeframe: str  # 1h, 4h, 1d, 1w
    feature_data: Dict[str, Any]
    metadata: Dict[str, Any]


@dataclass
class PredictionResult:
    """预测结果"""
    symbol: str
    model_type: str
    timeframe: str
    predictions: List[float]
    confidence_scores: List[float]
    prediction_timestamp: int
    model_version: str
    metadata: Dict[str, Any]


class MLModel(ABC):
    """机器学习模型抽象基类"""
    
    def __init__(self, model_name: str, version: str):
        self.model_name = model_name
        self.version = version
        self.logger = logging.getLogger(f"{model_name}_model")
        self.model = None
        self.scaler = None
        self.is_trained = False
    
    @abstractmethod
    async def train(self, training_data: pd.DataFrame, **kwargs) -> bool:
        """训练模型"""
        pass
    
    @abstractmethod
    async def predict(self, input_data: np.ndarray) -> Tuple[List[float], List[float]]:
        """进行预测"""
        pass
    
    @abstractmethod
    async def save_model(self, path: str):
        """保存模型"""
        pass
    
    @abstractmethod
    async def load_model(self, path: str):
        """加载模型"""
        pass
    
    def get_model_info(self) -> Dict[str, Any]:
        """获取模型信息"""
        return {
            'name': self.model_name,
            'version': self.version,
            'is_trained': self.is_trained,
            'last_updated': int(time.time() * 1000)
        }


class PricePredictionLSTM(MLModel):
    """基于LSTM的价格预测模型"""
    
    def __init__(self, model_name: str = "price_lstm", version: str = "2.0.0"):
        super().__init__(model_name, version)
        self.sequence_length = 60  # 使用60个时间步
        self.prediction_horizon = 5  # 预测未来5个时间步
        self.feature_columns = [
            'open', 'high', 'low', 'close', 'volume',
            'rsi', 'macd', 'macd_signal', 'bb_upper', 'bb_lower',
            'sma_20', 'ema_20', 'volume_sma_20'
        ]
    
    async def train(self, training_data: pd.DataFrame, **kwargs) -> bool:
        """训练LSTM价格预测模型"""
        try:
            self.logger.info(f"开始训练 {self.model_name} 模型...")
            
            # 准备训练数据
            X_train, y_train = self._prepare_training_data(training_data)
            
            # 构建LSTM模型
            self.model = keras.Sequential([
                keras.layers.LSTM(128, return_sequences=True, input_shape=(self.sequence_length, len(self.feature_columns))),
                keras.layers.Dropout(0.2),
                keras.layers.LSTM(64, return_sequences=True),
                keras.layers.Dropout(0.2),
                keras.layers.LSTM(32),
                keras.layers.Dropout(0.2),
                keras.layers.Dense(16, activation='relu'),
                keras.layers.Dense(self.prediction_horizon)
            ])
            
            # 编译模型
            self.model.compile(
                optimizer=keras.optimizers.Adam(learning_rate=0.001),
                loss='mse',
                metrics=['mae']
            )
            
            # 训练模型
            history = self.model.fit(
                X_train, y_train,
                batch_size=32,
                epochs=kwargs.get('epochs', 50),
                validation_split=0.2,
                callbacks=[
                    keras.callbacks.EarlyStopping(patience=10, restore_best_weights=True),
                    keras.callbacks.ReduceLROnPlateau(patience=5, factor=0.5)
                ],
                verbose=1
            )
            
            self.is_trained = True
            self.logger.info(f"✅ {self.model_name} 模型训练完成")
            
            # 保存训练历史
            self.training_history = {
                'loss': history.history['loss'],
                'val_loss': history.history['val_loss'],
                'mae': history.history['mae'],
                'val_mae': history.history['val_mae']
            }
            
            return True
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型训练失败: {e}")
            return False
    
    def _prepare_training_data(self, data: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """准备训练数据"""
        # 确保所有特征列都存在
        for col in self.feature_columns:
            if col not in data.columns:
                data[col] = 0  # 缺失的特征用0填充
        
        # 提取特征
        features = data[self.feature_columns].values
        
        # 数据标准化
        if self.scaler is None:
            self.scaler = StandardScaler()
            features = self.scaler.fit_transform(features)
        else:
            features = self.scaler.transform(features)
        
        # 创建序列数据
        X, y = [], []
        
        for i in range(self.sequence_length, len(features) - self.prediction_horizon):
            X.append(features[i-self.sequence_length:i])
            # 预测目标：未来5个close价格
            y.append(data['close'].values[i:i+self.prediction_horizon])
        
        return np.array(X), np.array(y)
    
    async def predict(self, input_data: np.ndarray) -> Tuple[List[float], List[float]]:
        """进行价格预测"""
        try:
            if not self.is_trained or self.model is None:
                raise ValueError(f"{self.model_name} 模型未训练")
            
            # 标准化输入数据
            if self.scaler:
                input_data = self.scaler.transform(input_data.reshape(-1, len(self.feature_columns)))
                input_data = input_data.reshape(1, self.sequence_length, -1)
            
            # 进行预测
            predictions = self.model.predict(input_data, verbose=0)
            
            # 计算置信度（基于历史误差）
            confidence_scores = self._calculate_confidence(predictions[0])
            
            return predictions[0].tolist(), confidence_scores
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 预测失败: {e}")
            return [], []
    
    def _calculate_confidence(self, predictions: np.ndarray) -> List[float]:
        """计算预测置信度"""
        # 基于模型历史表现的简单置信度计算
        # 这里可以实现更复杂的置信度算法
        
        base_confidence = 0.85  # 基础置信度
        
        # 基于预测值范围的置信度调整
        pred_range = np.max(predictions) - np.min(predictions)
        pred_mean = np.mean(predictions)
        
        if pred_mean > 0:
            range_ratio = pred_range / pred_mean
            if range_ratio > 0.1:  # 预测范围过大，降低置信度
                confidence_adjustment = max(0.1, 1.0 - range_ratio)
            else:
                confidence_adjustment = 1.0
        else:
            confidence_adjustment = 0.5
        
        confidence_scores = [base_confidence * confidence_adjustment] * len(predictions)
        
        return confidence_scores
    
    async def save_model(self, path: str):
        """保存模型"""
        try:
            # 保存Keras模型
            model_path = f"{path}/{self.model_name}_{self.version}.h5"
            self.model.save(model_path)
            
            # 保存标准化器
            scaler_path = f"{path}/{self.model_name}_{self.version}_scaler.pkl"
            joblib.dump(self.scaler, scaler_path)
            
            # 保存模型信息
            info_path = f"{path}/{self.model_name}_{self.version}_info.json"
            model_info = {
                'model_name': self.model_name,
                'version': self.version,
                'sequence_length': self.sequence_length,
                'prediction_horizon': self.prediction_horizon,
                'feature_columns': self.feature_columns,
                'is_trained': self.is_trained,
                'training_history': getattr(self, 'training_history', {})
            }
            
            with open(info_path, 'w') as f:
                json.dump(model_info, f, indent=2)
            
            self.logger.info(f"✅ {self.model_name} 模型保存成功: {path}")
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型保存失败: {e}")
    
    async def load_model(self, path: str):
        """加载模型"""
        try:
            # 加载Keras模型
            model_path = f"{path}/{self.model_name}_{self.version}.h5"
            self.model = keras.models.load_model(model_path)
            
            # 加载标准化器
            scaler_path = f"{path}/{self.model_name}_{self.version}_scaler.pkl"
            self.scaler = joblib.load(scaler_path)
            
            # 加载模型信息
            info_path = f"{path}/{self.model_name}_{self.version}_info.json"
            with open(info_path, 'r') as f:
                model_info = json.load(f)
            
            self.is_trained = model_info.get('is_trained', False)
            self.training_history = model_info.get('training_history', {})
            
            self.logger.info(f"✅ {self.model_name} 模型加载成功: {path}")
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型加载失败: {e}")


class TrendPredictionCNN(MLModel):
    """基于CNN的趋势预测模型"""
    
    def __init__(self, model_name: str = "trend_cnn", version: str = "2.0.0"):
        super().__init__(model_name, version)
        self.lookback_window = 30  # 30天历史数据
        self.feature_channels = 5  # OHLCV作为5个通道
        self.trend_classes = ['strong_down', 'down', 'sideways', 'up', 'strong_up']
    
    async def train(self, training_data: pd.DataFrame, **kwargs) -> bool:
        """训练CNN趋势预测模型"""
        try:
            self.logger.info(f"开始训练 {self.model_name} 模型...")
            
            # 准备训练数据
            X_train, y_train = self._prepare_training_data(training_data)
            
            # 构建CNN模型
            self.model = keras.Sequential([
                keras.layers.Conv1D(64, 3, activation='relu', input_shape=(self.lookback_window, self.feature_channels)),
                keras.layers.MaxPooling1D(2),
                keras.layers.Conv1D(32, 3, activation='relu'),
                keras.layers.MaxPooling1D(2),
                keras.layers.Conv1D(16, 3, activation='relu'),
                keras.layers.GlobalAveragePooling1D(),
                keras.layers.Dense(64, activation='relu'),
                keras.layers.Dropout(0.3),
                keras.layers.Dense(32, activation='relu'),
                keras.layers.Dense(len(self.trend_classes), activation='softmax')
            ])
            
            # 编译模型
            self.model.compile(
                optimizer=keras.optimizers.Adam(learning_rate=0.001),
                loss='sparse_categorical_crossentropy',
                metrics=['accuracy']
            )
            
            # 训练模型
            history = self.model.fit(
                X_train, y_train,
                batch_size=64,
                epochs=kwargs.get('epochs', 100),
                validation_split=0.2,
                callbacks=[
                    keras.callbacks.EarlyStopping(patience=15, restore_best_weights=True),
                    keras.callbacks.ReduceLROnPlateau(patience=8, factor=0.5)
                ],
                verbose=1
            )
            
            self.is_trained = True
            self.logger.info(f"✅ {self.model_name} 模型训练完成")
            
            # 保存训练历史
            self.training_history = {
                'loss': history.history['loss'],
                'val_loss': history.history['val_loss'],
                'accuracy': history.history['accuracy'],
                'val_accuracy': history.history['val_accuracy']
            }
            
            return True
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型训练失败: {e}")
            return False
    
    def _prepare_training_data(self, data: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """准备CNN训练数据"""
        # 创建图像化的价格数据
        images = []
        labels = []
        
        for i in range(self.lookback_window, len(data) - 1):
            # 提取30天的OHLCV数据
            window_data = data.iloc[i-self.lookback_window:i]
            
            # 创建5通道图像 (OHLCV)
            image = np.zeros((self.lookback_window, self.feature_channels))
            
            image[:, 0] = window_data['open'].values  # 开盘价通道
            image[:, 1] = window_data['high'].values  # 最高价通道
            image[:, 2] = window_data['low'].values   # 最低价通道
            image[:, 3] = window_data['close'].values # 收盘价通道
            image[:, 4] = window_data['volume'].values / window_data['volume'].max()  # 成交量通道（标准化）
            
            images.append(image)
            
            # 标签：基于未来价格变化确定趋势
            future_return = (data['close'].iloc[i+1] - data['close'].iloc[i]) / data['close'].iloc[i]
            
            if future_return > 0.05:
                labels.append(4)  # strong_up
            elif future_return > 0.01:
                labels.append(3)  # up
            elif future_return > -0.01:
                labels.append(2)  # sideways
            elif future_return > -0.05:
                labels.append(1)  # down
            else:
                labels.append(0)  # strong_down
        
        return np.array(images), np.array(labels)
    
    async def predict(self, input_data: np.ndarray) -> Tuple[List[float], List[float]]:
        """进行趋势预测"""
        try:
            if not self.is_trained or self.model is None:
                raise ValueError(f"{self.model_name} 模型未训练")
            
            # 进行预测
            predictions = self.model.predict(input_data.reshape(1, self.lookback_window, self.feature_channels), verbose=0)
            
            # 获取预测概率
            trend_probabilities = predictions[0].tolist()
            
            # 计算置信度（最高概率）
            confidence_scores = [max(trend_probabilities)]
            
            return trend_probabilities, confidence_scores
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 预测失败: {e}")
            return [], []


class AnomalyDetectionIsolationForest(MLModel):
    """基于Isolation Forest的异常检测模型"""
    
    def __init__(self, model_name: str = "anomaly_isolation_forest", version: str = "2.0.0"):
        super().__init__(model_name, version)
        self.contamination = 0.1  # 异常比例
        self.feature_columns = [
            'price_change_1h', 'price_change_24h', 'volume_change_24h',
            'rsi', 'macd', 'volatility', 'spread'
        ]
    
    async def train(self, training_data: pd.DataFrame, **kwargs) -> bool:
        """训练异常检测模型"""
        try:
            self.logger.info(f"开始训练 {self.model_name} 模型...")
            
            # 准备训练数据
            features = training_data[self.feature_columns].values
            
            # 数据标准化
            if self.scaler is None:
                self.scaler = StandardScaler()
                features = self.scaler.fit_transform(features)
            else:
                features = self.scaler.transform(features)
            
            # 创建Isolation Forest模型
            self.model = IsolationForest(
                contamination=self.contamination,
                random_state=42,
                n_estimators=100
            )
            
            # 训练模型
            self.model.fit(features)
            
            self.is_trained = True
            self.logger.info(f"✅ {self.model_name} 模型训练完成")
            
            return True
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型训练失败: {e}")
            return False
    
    async def predict(self, input_data: np.ndarray) -> Tuple[List[float], List[float]]:
        """进行异常检测"""
        try:
            if not self.is_trained or self.model is None:
                raise ValueError(f"{self.model_name} 模型未训练")
            
            # 标准化输入数据
            if self.scaler:
                input_data = self.scaler.transform(input_data)
            
            # 进行预测 (-1表示异常, 1表示正常)
            predictions = self.model.predict(input_data)
            
            # 计算异常分数 (分数越低越可能是异常)
            anomaly_scores = self.model.decision_function(input_data)
            
            # 转换为概率形式
            anomaly_probabilities = 1 / (1 + np.exp(anomaly_scores))
            
            # 置信度：异常概率越高，置信度越高（对于异常检测）
            confidence_scores = anomaly_probabilities.tolist()
            
            return anomaly_probabilities.tolist(), confidence_scores
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 预测失败: {e}")
            return [], []
    
    async def save_model(self, path: str):
        """保存模型"""
        try:
            # 保存Isolation Forest模型
            model_path = f"{path}/{self.model_name}_{self.version}.pkl"
            joblib.dump(self.model, model_path)
            
            # 保存标准化器
            scaler_path = f"{path}/{self.model_name}_{self.version}_scaler.pkl"
            joblib.dump(self.scaler, scaler_path)
            
            # 保存模型信息
            info_path = f"{path}/{self.model_name}_{self.version}_info.json"
            model_info = {
                'model_name': self.model_name,
                'version': self.version,
                'contamination': self.contamination,
                'feature_columns': self.feature_columns,
                'is_trained': self.is_trained
            }
            
            with open(info_path, 'w') as f:
                json.dump(model_info, f, indent=2)
            
            self.logger.info(f"✅ {self.model_name} 模型保存成功: {path}")
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型保存失败: {e}")
    
    async def load_model(self, path: str):
        """加载模型"""
        try:
            # 加载Isolation Forest模型
            model_path = f"{path}/{self.model_name}_{self.version}.pkl"
            self.model = joblib.load(model_path)
            
            # 加载标准化器
            scaler_path = f"{path}/{self.model_name}_{self.version}_scaler.pkl"
            self.scaler = joblib.load(scaler_path)
            
            # 加载模型信息
            info_path = f"{path}/{self.model_name}_{self.version}_info.json"
            with open(info_path, 'r') as f:
                model_info = json.load(f)
            
            self.is_trained = model_info.get('is_trained', False)
            
            self.logger.info(f"✅ {self.model_name} 模型加载成功: {path}")
            
        except Exception as e:
            self.logger.error(f"{self.model_name} 模型加载失败: {e}")


class MLPredictionService(BaseMicroservice):
    """机器学习预测微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="ml-prediction",
            service_id=f"ml-prediction-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8082,
            version="2.0.0",
            description="机器学习预测服务 - 价格预测、趋势分析、异常检测",
            dependencies=["redis", "data-ingestion"],
            tags={
                "type": "ml_prediction",
                "models": "lstm,cnn,isolation_forest",
                "predictions": "price,trend,anomaly,volatility"
            }
        )
        
        super().__init__(config)
        
        # 模型管理
        self.models: Dict[str, MLModel] = {}
        self.model_registry = ModelRegistry(self.redis_client)
        
        # 预测缓存
        self.prediction_cache = {}
        self.cache_ttl = 300  # 5分钟缓存
        
        # 预测结果存储
        self.prediction_storage = PredictionStorage(self.redis_client)
        
        # A/B测试框架
        self.ab_test_framework = ABTestFramework(self.redis_client)
        
        # 模型性能监控
        self.performance_monitor = ModelPerformanceMonitor()
        
        # 特征工程
        self.feature_engineering = FeatureEngineering()
    
    async def _initialize_components(self):
        """初始化ML预测组件"""
        self.logger.info("初始化ML预测组件...")
        
        # 初始化模型
        await self._initialize_models()
        
        # 初始化模型注册表
        await self.model_registry.initialize()
        
        # 初始化预测存储
        await self.prediction_storage.initialize()
        
        # 初始化A/B测试框架
        await self.ab_test_framework.initialize()
        
        # 初始化性能监控
        await self.performance_monitor.initialize()
        
        # 初始化特征工程
        await self.feature_engineering.initialize()
        
        self.logger.info("✅ ML预测组件初始化完成")
    
    async def _initialize_models(self):
        """初始化机器学习模型"""
        # 价格预测LSTM模型
        price_model = PricePredictionLSTM()
        self.models['price_lstm'] = price_model
        
        # 趋势预测CNN模型
        trend_model = TrendPredictionCNN()
        self.models['trend_cnn'] = trend_model
        
        # 异常检测Isolation Forest模型
        anomaly_model = AnomalyDetectionIsolationForest()
        self.models['anomaly_isolation_forest'] = anomaly_model
        
        # 尝试加载预训练模型
        for model_name, model in self.models.items():
            try:
                model_path = f"models/{model_name}"
                if os.path.exists(model_path):
                    await model.load_model(model_path)
                    self.logger.info(f"✅ 加载预训练模型: {model_name}")
                else:
                    self.logger.warning(f"⚠️ 未找到预训练模型: {model_name}")
            except Exception as e:
                self.logger.error(f"加载模型 {model_name} 失败: {e}")
        
        self.logger.info(f"✅ 初始化 {len(self.models)} 个ML模型")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动ML预测业务逻辑...")
        
        # 启动模型重训练任务
        retraining_task = asyncio.create_task(self._model_retraining_loop())
        
        # 启动在线学习任务
        online_learning_task = asyncio.create_task(self._online_learning_loop())
        
        # 启动预测请求处理任务
        prediction_task = asyncio.create_task(self._prediction_request_loop())
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("ML预测主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._model_retraining_loop()),
            asyncio.create_task(self._online_learning_loop()),
            asyncio.create_task(self._prediction_request_loop()),
            asyncio.create_task(self._performance_monitoring_loop()),
            asyncio.create_task(self._ab_test_evaluation_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _model_retraining_loop(self):
        """模型重训练循环"""
        self.logger.info("模型重训练循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每6小时检查一次是否需要重训练
                await asyncio.sleep(6 * 3600)
                
                for model_name, model in self.models.items():
                    # 检查模型性能
                    performance = await self.performance_monitor.get_model_performance(model_name)
                    
                    if performance and performance.get('accuracy', 1.0) < 0.7:  # 准确率低于70%
                        self.logger.warning(f"模型 {model_name} 性能下降，开始重训练...")
                        
                        # 获取新数据
                        new_data = await self._get_training_data(model_name)
                        
                        if new_data is not None and len(new_data) > 1000:
                            # 重训练模型
                            success = await model.train(new_data, epochs=30)
                            
                            if success:
                                # 保存新模型
                                await model.save_model(f"models/{model_name}")
                                
                                # 更新模型版本
                                model.version = f"{model.version.split('.')[0]}.{int(model.version.split('.')[1]) + 1}.0"
                                
                                self.logger.info(f"✅ 模型 {model_name} 重训练完成")
                            else:
                                self.logger.error(f"❌ 模型 {model_name} 重训练失败")
                
            except Exception as e:
                self.logger.error(f"模型重训练循环异常: {e}")
                await asyncio.sleep(300)  # 错误后等待5分钟
    
    async def _online_learning_loop(self):
        """在线学习循环"""
        self.logger.info("在线学习循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每小时进行一次在线学习
                await asyncio.sleep(3600)
                
                # 获取最新的预测结果和实际值
                recent_predictions = await self.prediction_storage.get_recent_predictions(hours=1)
                
                for pred in recent_predictions:
                    # 获取对应的实际值
                    actual_value = await self._get_actual_value(pred)
                    
                    if actual_value is not None:
                        # 更新模型（如果支持在线学习）
                        model_name = pred['model_type']
                        if model_name in self.models:
                            model = self.models[model_name]
                            
                            # 这里可以实现在线学习逻辑
                            # 例如：使用新数据微调模型参数
                            self.logger.info(f"使用新数据更新模型 {model_name}")
                
            except Exception as e:
                self.logger.error(f"在线学习循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _prediction_request_loop(self):
        """预测请求处理循环"""
        self.logger.info("预测请求处理循环启动...")
        
        prediction_queue = "ml_prediction:requests"
        
        while not self._shutdown_event.is_set():
            try:
                # 从Redis获取预测请求
                result = await self.redis.brpop(prediction_queue, timeout=1.0)
                
                if result:
                    _, request_json = result
                    request_data = json.loads(request_json.decode())
                    
                    # 处理预测请求
                    prediction_result = await self._handle_prediction_request(request_data)
                    
                    if prediction_result:
                        # 存储预测结果
                        await self.prediction_storage.store_prediction(prediction_result)
                        
                        # 发布预测结果
                        await self._publish_prediction_result(prediction_result)
                        
                        # 记录性能指标
                        await self.performance_monitor.record_prediction(
                            prediction_result.model_type,
                            prediction_result
                        )
                
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                self.logger.error(f"预测请求处理异常: {e}")
                await asyncio.sleep(1)
        
        self.logger.info("预测请求处理循环完成")
    
    async def _handle_prediction_request(self, request_data: Dict) -> Optional[PredictionResult]:
        """处理预测请求"""
        try:
            # 解析请求
            symbol = request_data['symbol']
            model_type = request_data['model_type']
            timeframe = request_data['timeframe']
            feature_data = request_data['feature_data']
            metadata = request_data.get('metadata', {})
            
            # 检查缓存
            cache_key = f"prediction:{model_type}:{symbol}:{timeframe}:{hash(str(feature_data))}"
            cached_result = await self.redis.get(cache_key)
            
            if cached_result:
                self.logger.debug(f"预测缓存命中: {cache_key}")
                result_dict = json.loads(cached_result.decode())
                return PredictionResult(**result_dict)
            
            # 获取对应的模型
            model = self.models.get(model_type)
            if not model:
                self.logger.error(f"未找到模型: {model_type}")
                return None
            
            # 准备输入数据
            input_data = await self._prepare_model_input(model_type, feature_data)
            
            if input_data is None:
                return None
            
            # 进行预测
            predictions, confidence_scores = await model.predict(input_data)
            
            if not predictions:
                return None
            
            # 创建预测结果
            prediction_result = PredictionResult(
                symbol=symbol,
                model_type=model_type,
                timeframe=timeframe,
                predictions=predictions,
                confidence_scores=confidence_scores,
                prediction_timestamp=int(time.time() * 1000),
                model_version=model.version,
                metadata=metadata
            )
            
            # 缓存结果
            await self.redis.setex(cache_key, self.cache_ttl, json.dumps(asdict(prediction_result)))
            
            return prediction_result
            
        except Exception as e:
            self.logger.error(f"处理预测请求失败: {e}")
            return None
    
    async def _prepare_model_input(self, model_type: str, feature_data: Dict) -> Optional[np.ndarray]:
        """准备模型输入数据"""
        try:
            # 特征工程
            processed_features = await self.feature_engineering.process_features(feature_data, model_type)
            
            if not processed_features:
                return None
            
            # 转换为numpy数组
            if model_type == 'price_lstm':
                # LSTM需要序列输入
                return np.array(processed_features).reshape(1, -1, len(processed_features[0]))
            
            elif model_type == 'trend_cnn':
                # CNN需要图像格式的输入
                return np.array(processed_features).reshape(1, -1, len(processed_features[0]))
            
            elif model_type == 'anomaly_isolation_forest':
                # Isolation Forest需要特征向量
                return np.array(processed_features).reshape(1, -1)
            
            else:
                return np.array(processed_features).reshape(1, -1)
                
        except Exception as e:
            self.logger.error(f"准备模型输入失败: {e}")
            return None
    
    async def _get_training_data(self, model_type: str) -> Optional[pd.DataFrame]:
        """获取训练数据"""
        try:
            # 从数据摄取服务获取历史数据
            # 这里简化处理，实际应该从数据存储中获取
            
            # 模拟一些训练数据
            dates = pd.date_range(start='2023-01-01', periods=2000, freq='1h')
            
            data = pd.DataFrame({
                'timestamp': dates,
                'open': np.random.randn(2000) * 100 + 50000,
                'high': np.random.randn(2000) * 100 + 50100,
                'low': np.random.randn(2000) * 100 + 49900,
                'close': np.random.randn(2000) * 100 + 50050,
                'volume': np.random.randint(1000, 10000, 2000),
                'rsi': np.random.rand(2000) * 100,
                'macd': np.random.randn(2000),
                'macd_signal': np.random.randn(2000),
                'bb_upper': np.random.randn(2000) * 100 + 50200,
                'bb_lower': np.random.randn(2000) * 100 + 49800,
                'sma_20': np.random.randn(2000) * 50 + 50050,
                'ema_20': np.random.randn(2000) * 50 + 50050,
                'volume_sma_20': np.random.randint(1000, 10000, 2000)
            })
            
            return data
            
        except Exception as e:
            self.logger.error(f"获取训练数据失败: {e}")
            return None
    
    async def _get_actual_value(self, prediction: Dict) -> Optional[float]:
        """获取实际值用于验证预测"""
        try:
            # 这里简化处理，实际应该从数据源获取
            # 返回一个模拟的实际值
            
            if prediction['model_type'] == 'price_lstm':
                return float(np.random.randn() * 100 + 50000)
            
            elif prediction['model_type'] == 'trend_cnn':
                return float(np.random.randint(0, 5))  # 5个趋势类别
            
            elif prediction['model_type'] == 'anomaly_isolation_forest':
                return float(np.random.choice([1, -1]))  # 正常或异常
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取实际值失败: {e}")
            return None
    
    async def _publish_prediction_result(self, result: PredictionResult):
        """发布预测结果"""
        try:
            # 发布到Redis Pub/Sub
            channel = f"predictions:{result.model_type}:{result.symbol}"
            message = json.dumps(asdict(result))
            
            await self.redis.publish(channel, message)
            
            # 同时发布到通用预测频道
            await self.redis.publish("predictions:all", message)
            
        except Exception as e:
            self.logger.error(f"发布预测结果失败: {e}")
    
    async def _performance_monitoring_loop(self):
        """性能监控循环"""
        self.logger.info("性能监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟收集一次性能指标
                await asyncio.sleep(300)
                
                # 收集模型性能指标
                for model_name in self.models.keys():
                    performance = await self.performance_monitor.collect_metrics(model_name)
                    
                    if performance:
                        # 存储性能指标
                        await self.redis.hset(
                            f"model_performance:{model_name}",
                            mapping=performance
                        )
                        
                        # 检查是否需要告警
                        if performance.get('accuracy', 1.0) < 0.7:
                            self.logger.warning(f"模型 {model_name} 准确率低于阈值: {performance['accuracy']}")
                
            except Exception as e:
                self.logger.error(f"性能监控循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _ab_test_evaluation_loop(self):
        """A/B测试评估循环"""
        self.logger.info("A/B测试评估循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每小时评估一次A/B测试结果
                await asyncio.sleep(3600)
                
                # 获取A/B测试结果
                ab_results = await self.ab_test_framework.evaluate_tests()
                
                for result in ab_results:
                    if result.get('is_significant', False):
                        # 有显著差异，选择表现更好的模型
                        winner = result.get('winner')
                        if winner:
                            self.logger.info(f"A/B测试获胜者: {winner}")
                            
                            # 可以在这里实现模型切换逻辑
                
            except Exception as e:
                self.logger.error(f"A/B测试评估循环异常: {e}")
                await asyncio.sleep(300)


class ModelRegistry:
    """模型注册表"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化模型注册表"""
        self.logger.info("初始化模型注册表...")
    
    async def register_model(self, model_info: Dict):
        """注册模型"""
        try:
            model_key = f"model:{model_info['name']}:{model_info['version']}"
            await self.redis.hset(model_key, mapping=model_info)
            
            # 添加到模型列表
            models_key = f"models:{model_info['name']}"
            await self.redis.sadd(models_key, model_info['version'])
            
        except Exception as e:
            self.logger.error(f"注册模型失败: {e}")
    
    async def get_model_info(self, model_name: str, version: str) -> Optional[Dict]:
        """获取模型信息"""
        try:
            model_key = f"model:{model_name}:{version}"
            model_data = await self.redis.hgetall(model_key)
            
            if model_data:
                return {k.decode(): v.decode() for k, v in model_data.items()}
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取模型信息失败: {e}")
            return None


class PredictionStorage:
    """预测结果存储"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化预测存储"""
        self.logger.info("初始化预测结果存储...")
    
    async def store_prediction(self, prediction: PredictionResult):
        """存储预测结果"""
        try:
            # 存储到时间序列
            key = f"predictions:{prediction.model_type}:{prediction.symbol}"
            value = json.dumps(asdict(prediction))
            score = prediction.prediction_timestamp
            
            await self.redis.zadd(key, {value: score})
            await self.redis.expire(key, 86400 * 7)  # 保留7天
            
            # 存储到最新预测
            latest_key = f"latest_prediction:{prediction.model_type}:{prediction.symbol}"
            await self.redis.set(latest_key, value, ex=3600)  # 保留1小时
            
        except Exception as e:
            self.logger.error(f"存储预测结果失败: {e}")
    
    async def get_recent_predictions(self, hours: int = 1) -> List[Dict]:
        """获取最近的预测结果"""
        try:
            end_time = int(time.time() * 1000)
            start_time = end_time - hours * 3600 * 1000
            
            # 这里简化处理，实际应该从各个预测键中获取
            return []
            
        except Exception as e:
            self.logger.error(f"获取最近预测结果失败: {e}")
            return []


class ModelPerformanceMonitor:
    """模型性能监控"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.performance_data = {}
    
    async def initialize(self):
        """初始化性能监控"""
        self.logger.info("初始化模型性能监控...")
    
    async def collect_metrics(self, model_name: str) -> Dict:
        """收集模型性能指标"""
        # 这里简化处理，实际应该计算真实的性能指标
        return {
            'accuracy': 0.85,
            'precision': 0.82,
            'recall': 0.88,
            'f1_score': 0.85,
            'timestamp': int(time.time() * 1000)
        }
    
    async def record_prediction(self, model_name: str, prediction: PredictionResult):
        """记录预测结果用于性能评估"""
        try:
            if model_name not in self.performance_data:
                self.performance_data[model_name] = {
                    'total_predictions': 0,
                    'correct_predictions': 0,
                    'recent_predictions': deque(maxlen=100)
                }
            
            self.performance_data[model_name]['total_predictions'] += 1
            self.performance_data[model_name]['recent_predictions'].append(prediction)
            
        except Exception as e:
            self.logger.error(f"记录预测结果失败: {e}")


class ABTestFramework:
    """A/B测试框架"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化A/B测试框架"""
        self.logger.info("初始化A/B测试框架...")
    
    async def evaluate_tests(self) -> List[Dict]:
        """评估A/B测试结果"""
        # 这里简化处理，实际应该进行统计显著性测试
        return []


class FeatureEngineering:
    """特征工程"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化特征工程"""
        self.logger.info("初始化特征工程...")
    
    async def process_features(self, raw_data: Dict, model_type: str) -> Optional[List]:
        """处理特征数据"""
        try:
            if model_type == 'price_lstm':
                return self._process_lstm_features(raw_data)
            
            elif model_type == 'trend_cnn':
                return self._process_cnn_features(raw_data)
            
            elif model_type == 'anomaly_isolation_forest':
                return self._process_anomaly_features(raw_data)
            
            else:
                return list(raw_data.values())
                
        except Exception as e:
            self.logger.error(f"特征工程处理失败: {e}")
            return None
    
    def _process_lstm_features(self, data: Dict) -> List:
        """处理LSTM特征"""
        # 这里简化处理，实际应该进行复杂的特征工程
        features = []
        for key in ['open', 'high', 'low', 'close', 'volume', 'rsi', 'macd', 'macd_signal', 'bb_upper', 'bb_lower', 'sma_20', 'ema_20', 'volume_sma_20']:
            features.append(data.get(key, 0))
        return features
    
    def _process_cnn_features(self, data: Dict) -> List:
        """处理CNN特征"""
        return self._process_lstm_features(data)
    
    def _process_anomaly_features(self, data: Dict) -> List:
        """处理异常检测特征"""
        features = []
        for key in ['price_change_1h', 'price_change_24h', 'volume_change_24h', 'rsi', 'macd', 'volatility', 'spread']:
            features.append(data.get(key, 0))
        return features


# 使用示例和测试
async def test_ml_prediction_service():
    """测试ML预测服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("🧠 启动ML预测服务测试...")
    
    # 创建服务
    service = MLPredictionService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ ML预测服务已启动，运行30秒...")
        
        # 模拟一些预测请求
        for i in range(3):
            # 创建预测请求
            request_data = {
                'symbol': 'BTCUSDT',
                'model_type': 'price_lstm',
                'timeframe': '1h',
                'feature_data': {
                    'open': 50000,
                    'high': 50100,
                    'low': 49900,
                    'close': 50050,
                    'volume': 1000,
                    'rsi': 50,
                    'macd': 0.5,
                    'macd_signal': 0.3,
                    'bb_upper': 50200,
                    'bb_lower': 49800,
                    'sma_20': 50050,
                    'ema_20': 50060,
                    'volume_sma_20': 950
                },
                'metadata': {'request_id': f'test_{i}'}
            }
            
            # 发送预测请求
            await service.redis.lpush("ml_prediction:requests", json.dumps(request_data))
            
            print(f"📊 发送预测请求 {i+1}")
            
            await asyncio.sleep(5)
        
        # 等待处理完成
        await asyncio.sleep(10)
        
        print("🛑 停止ML预测服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ ML预测服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_ml_prediction_service())