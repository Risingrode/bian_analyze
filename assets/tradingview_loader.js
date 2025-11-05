// Load TradingView script once
if (!window.__tv_script_loaded) {
  const s = document.createElement('script');
  s.src = 'https://s3.tradingview.com/tv.js';
  s.async = true;
  document.head.appendChild(s);
  window.__tv_script_loaded = true;
}

function tvIntervalMap(iv) {
  const map = { '1m':'1','3m':'3','5m':'5','15m':'15','30m':'30','1h':'60','2h':'120','4h':'240','6h':'360','8h':'480','12h':'720','1d':'D','3d':'3D','1w':'W','1M':'M' };
  return map[iv] || '60';
}

window.dash_clientside = Object.assign({}, window.dash_clientside, {
  tv: {
    render: function(symbol, interval) {
      var cont = document.getElementById('tv-chart');
      if (!cont) { return window.dash_clientside.no_update; }
      function ready(){
        if (!window.TradingView || !window.TradingView.widget) { setTimeout(ready, 150); return; }
        cont.innerHTML = '';
        var tvInt = tvIntervalMap(interval);
        var tvSym = 'BINANCE:' + (symbol || 'BTCUSDT');
        try {
          window.tvWidget = new TradingView.widget({
            autosize: true,
            symbol: tvSym,
            interval: tvInt,
            container_id: 'tv-chart',
            timezone: 'Etc/UTC',
            theme: 'dark',
            style: '1',
            locale: 'zh_CN',
            hide_legend: false,
            enable_publishing: false,
            hide_top_toolbar: false,
            withdateranges: true,
            save_image: false,
            studies: ['Volume@tv-basicstudies','MACD@tv-basicstudies','BollingerBands@tv-basicstudies','RSI@tv-basicstudies'],
            toolbar_bg: '#131722'
          });
        } catch(e) {
          console.warn('TV init error', e);
        }
      }
      ready();
      return '';
    }
  }
});

