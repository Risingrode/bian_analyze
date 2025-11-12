import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

// 自定义指标
const errorRate = new Rate('errors');
const apiLatency = new Trend('api_latency');
const successCounter = new Counter('successful_requests');

// 测试配置
export const options = {
  stages: [
    { duration: '2m', target: 100 }, // 逐步增加到100用户
    { duration: '5m', target: 100 }, // 保持100用户5分钟
    { duration: '2m', target: 200 }, // 逐步增加到200用户
    { duration: '5m', target: 200 }, // 保持200用户5分钟
    { duration: '2m', target: 0 },   // 逐步减少到0用户
  ],
  thresholds: {
    http_req_duration: ['p(95)<2000'], // 95%的请求响应时间小于2秒
    http_req_failed: ['rate<0.1'],     // 错误率小于10%
    errors: ['rate<0.1'],               // 自定义错误率小于10%
  },
};

// 测试API端点
const API_ENDPOINTS = {
  blockchain: {
    health: 'http://blockchain-data-test:8087/health',
    protocols: 'http://blockchain-data-test:8087/api/blockchain/protocols',
    latest: 'http://blockchain-data-test:8087/api/blockchain/latest',
  },
  ai_advisory: {
    health: 'http://ai-advisory-test:8088/health',
    models: 'http://ai-advisory-test:8088/api/models',
    recommendations: 'http://ai-advisory-test:8088/api/recommendations',
  },
  defi_analytics: {
    health: 'http://defi-analytics-test:8089/health',
    protocols: 'http://defi-analytics-test:8089/api/defi/protocols',
    opportunities: 'http://defi-analytics-test:8089/api/defi/yield-opportunities',
  },
  social_sentiment: {
    health: 'http://social-sentiment-test:8090/health',
    market: 'http://social-sentiment-test:8090/api/sentiment/market',
    platforms: 'http://social-sentiment-test:8090/api/sentiment/platforms',
  },
  orchestration: {
    health: 'http://orchestration-test:8091/health',
    services: 'http://orchestration-test:8091/services',
    workflows: 'http://orchestration-test:8091/workflows',
  },
};

// 测试场景
export default function () {
  // 测试健康检查端点
  healthCheckTest();
  
  // 测试区块链数据服务
  blockchainDataTest();
  
  // 测试AI咨询服务
  aiAdvisoryTest();
  
  // 测试DeFi分析服务
  defiAnalyticsTest();
  
  // 测试社交情绪服务
  socialSentimentTest();
  
  // 测试编排服务
  orchestrationTest();
  
  // 随机等待时间，模拟真实用户行为
  sleep(Math.random() * 2 + 1); // 1-3秒随机等待
}

// 健康检查测试
function healthCheckTest() {
  const endpoints = [
    API_ENDPOINTS.blockchain.health,
    API_ENDPOINTS.ai_advisory.health,
    API_ENDPOINTS.defi_analytics.health,
    API_ENDPOINTS.social_sentiment.health,
    API_ENDPOINTS.orchestration.health,
  ];
  
  endpoints.forEach(endpoint => {
    const response = http.get(endpoint);
    
    const success = check(response, {
      'health check status is 200': (r) => r.status === 200,
      'health check response time < 500ms': (r) => r.timings.duration < 500,
    });
    
    if (success) {
      successCounter.add(1);
    } else {
      errorRate.add(1);
    }
    
    apiLatency.add(response.timings.duration);
  });
}

// 区块链数据服务测试
function blockchainDataTest() {
  // 获取协议数据
  let response = http.get(API_ENDPOINTS.blockchain.protocols);
  
  let success = check(response, {
    'blockchain protocols status is 200': (r) => r.status === 200,
    'blockchain protocols response time < 2000ms': (r) => r.timings.duration < 2000,
    'blockchain protocols has data': (r) => JSON.parse(r.body).length > 0,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
  
  // 获取最新数据
  response = http.get(API_ENDPOINTS.blockchain.latest);
  
  success = check(response, {
    'blockchain latest status is 200': (r) => r.status === 200,
    'blockchain latest response time < 1500ms': (r) => r.timings.duration < 1500,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
}

// AI咨询服务测试
function aiAdvisoryTest() {
  // 获取可用模型
  let response = http.get(API_ENDPOINTS.ai_advisory.models);
  
  let success = check(response, {
    'ai advisory models status is 200': (r) => r.status === 200,
    'ai advisory models response time < 1000ms': (r) => r.timings.duration < 1000,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
  
  // 测试投资建议
  const recommendationPayload = {
    user_id: 'test_user',
    assets: ['BTC', 'ETH'],
    risk_tolerance: 'medium',
    investment_amount: 10000
  };
  
  response = http.post(
    API_ENDPOINTS.ai_advisory.recommendations,
    JSON.stringify(recommendationPayload),
    { headers: { 'Content-Type': 'application/json' } }
  );
  
  success = check(response, {
    'ai advisory recommendations status is 200': (r) => r.status === 200,
    'ai advisory recommendations response time < 3000ms': (r) => r.timings.duration < 3000,
    'ai advisory has recommendations': (r) => JSON.parse(r.body).recommendations.length > 0,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
}

// DeFi分析服务测试
function defiAnalyticsTest() {
  // 获取DeFi协议
  let response = http.get(API_ENDPOINTS.defi_analytics.protocols);
  
  let success = check(response, {
    'defi analytics protocols status is 200': (r) => r.status === 200,
    'defi analytics protocols response time < 2000ms': (r) => r.timings.duration < 2000,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
  
  // 获取收益机会
  response = http.get(API_ENDPOINTS.defi_analytics.opportunities);
  
  success = check(response, {
    'defi analytics opportunities status is 200': (r) => r.status === 200,
    'defi analytics opportunities response time < 2500ms': (r) => r.timings.duration < 2500,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
}

// 社交情绪服务测试
function socialSentimentTest() {
  // 获取市场情绪
  let response = http.get(API_ENDPOINTS.social_sentiment.market);
  
  let success = check(response, {
    'social sentiment market status is 200': (r) => r.status === 200,
    'social sentiment market response time < 1500ms': (r) => r.timings.duration < 1500,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
  
  // 获取平台情绪
  response = http.get(API_ENDPOINTS.social_sentiment.platforms);
  
  success = check(response, {
    'social sentiment platforms status is 200': (r) => r.status === 200,
    'social sentiment platforms response time < 1500ms': (r) => r.timings.duration < 1500,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
}

// 编排服务测试
function orchestrationTest() {
  // 获取服务列表
  let response = http.get(API_ENDPOINTS.orchestration.services);
  
  let success = check(response, {
    'orchestration services status is 200': (r) => r.status === 200,
    'orchestration services response time < 1000ms': (r) => r.timings.duration < 1000,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
  
  // 获取工作流列表
  response = http.get(API_ENDPOINTS.orchestration.workflows);
  
  success = check(response, {
    'orchestration workflows status is 200': (r) => r.status === 200,
    'orchestration workflows response time < 1000ms': (r) => r.timings.duration < 1000,
  });
  
  if (success) {
    successCounter.add(1);
  } else {
    errorRate.add(1);
  }
  
  apiLatency.add(response.timings.duration);
}

// 测试结束钩子
export function teardown() {
  console.log('负载测试完成');
  console.log(`成功率: ${(1 - errorRate.value) * 100}%`);
  console.log(`平均响应时间: ${apiLatency.avg}ms`);
  console.log(`成功请求数: ${successCounter.value}`);
}

// 测试开始钩子
export function setup() {
  console.log('开始负载测试');
  console.log(`测试配置: ${JSON.stringify(options, null, 2)}`);
}