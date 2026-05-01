"""
六爻占卜 + AI解卦 Web应用
后端：Flask + DeepSeek API
前端：单页HTML（中式风格）
"""

import os
import random
import json
from flask import Flask, request, jsonify, render_template
from hexagram_data import (
    HEXAGRAM_NAME_MAP, HEXAGRAM_DETAILS, TRIGRAM_MAP,
    get_hexagram_by_name
)

app = Flask(__name__)

# DeepSeek API配置 - 优先从环境变量读取，其次从桌面API.txt
DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY', '')
if not DEEPSEEK_API_KEY:
    api_file = '/mnt/c/Users/28276/Desktop/API.txt'
    try:
        with open(api_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if 'deepseek' in line.lower():
                    parts = line.replace('：', ':').split(':')
                    if len(parts) >= 2:
                        key = parts[-1].strip()
                        if key.startswith('sk-'):
                            DEEPSEEK_API_KEY = key
                            os.environ['DEEPSEEK_API_KEY'] = key
                            break
    except:
        pass
DEEPSEEK_API_URL = 'https://api.deepseek.com/chat/completions'

def coin_toss():
    """
    模拟抛一枚硬币
    正面(阳) = 3，反面(阴) = 2
    """
    return 3 if random.random() > 0.5 else 2

def toss_three_coins():
    """
    抛三枚硬币，计算总和
    老阳(9)：三正  → 阳爻，变爻
    少阴(8)：两反一正 → 阴爻，不变
    少阳(7)：两正一反 → 阳爻，不变
    老阴(6)：三反  → 阴爻，变爻
    返回：(阴阳, 是否变爻)
    """
    c1, c2, c3 = coin_toss(), coin_toss(), coin_toss()
    total = c1 + c2 + c3
    
    if total == 9:    # 老阳
        return '阳', True
    elif total == 6:  # 老阴
        return '阴', True
    elif total == 7:  # 少阳
        return '阳', False
    else:             # 少阴 (8)
        return '阴', False

def get_trigram_name(yao_list):
    """根据三个爻获取八卦名称"""
    pattern = ''.join(['1' if y == '阳' else '0' for y in yao_list])
    return TRIGRAM_MAP.get(pattern, '未知')

def perform_divination():
    """
    完整起卦流程
    返回：
    {
        'yao_results': [...],
        'ben_gua': '本卦名',
        'bian_gua': '变卦名(如有)',
        'has_changing': bool,
        'changing_yao_positions': [位置列表],
        'upper_trigram': '上卦',
        'lower_trigram': '下卦',
        'ben_details': {...},
        'bian_details': {...}
    }
    """
    results = []
    for i in range(6):
        yin_yang, is_changing = toss_three_coins()
        results.append({
            'position': i + 1,
            'yin_yang': yin_yang,
            'is_changing': is_changing,
            'symbol': '—' if yin_yang == '阳' else '- -'
        })
    
    # 本卦上下卦
    lower_yao = [r['yin_yang'] for r in results[:3]]
    upper_yao = [r['yin_yang'] for r in results[3:]]
    lower_trigram = get_trigram_name(lower_yao)
    upper_trigram = get_trigram_name(upper_yao)
    
    # 本卦名
    ben_gua_name = HEXAGRAM_NAME_MAP.get((upper_trigram, lower_trigram), '未知卦')
    ben_details = get_hexagram_by_name(ben_gua_name)
    
    # 变卦
    changing_positions = [r['position'] for r in results if r['is_changing']]
    has_changing = len(changing_positions) > 0
    
    bian_details = None
    bian_gua_name = None
    if has_changing:
        bian_yao = []
        for r in results:
            if r['is_changing']:
                bian_yao.append('阴' if r['yin_yang'] == '阳' else '阳')
            else:
                bian_yao.append(r['yin_yang'])
        
        bian_lower = get_trigram_name(bian_yao[:3])
        bian_upper = get_trigram_name(bian_yao[3:])
        bian_gua_name = HEXAGRAM_NAME_MAP.get((bian_upper, bian_lower), '未知卦')
        bian_details = get_hexagram_by_name(bian_gua_name)
    
    return {
        'yao_results': results,
        'ben_gua': ben_gua_name,
        'bian_gua': bian_gua_name,
        'has_changing': has_changing,
        'changing_yao_positions': changing_positions,
        'upper_trigram': upper_trigram,
        'lower_trigram': lower_trigram,
        'ben_details': ben_details,
        'bian_details': bian_details
    }
    

def build_ai_prompt(result, question):
    """构建发给DeepSeek的提示词"""
    yao_text = '\n'.join([
        f"第{r['position']}爻：{'⚊ 阳爻' if r['yin_yang'] == '阳' else '⚋ 阴爻'}{'（动爻）' if r['is_changing'] else '（不动）'}"
        for r in result['yao_results']
    ])
    
    ben = result['ben_details']
    ben_lines = '\n'.join(ben.get('lines', [])) if ben else ''
    
    prompt = f"""你是一位精通[周易]六爻占卜的资深大师，德高望重，洞察世事。用户前来求卦，请你根据卦象，为用户做详细解读。

## 用户提问
{question}

## 起卦结果

### 爻象（从下到上）
{yao_text}

### 本卦：{result['ben_gua']}
- 上卦：{result['upper_trigram']}，下卦：{result['lower_trigram']}
- 卦辞：{ben.get('judgment', '无') if ben else '无'}
- 象传：{ben.get('image', '无') if ben else '无'}
- 爻辞：
{ben_lines}

### 卦象含义
{ben.get('summary', '无') if ben else '无'}
"""

    if result['has_changing']:
        bian = result['bian_details']
        prompt += f"""
### 变卦：{result['bian_gua']}
（动爻位置：{'、'.join([str(p) + '爻' for p in result['changing_yao_positions']])}）
- 卦辞：{bian.get('judgment', '无') if bian else '无'}
- 象传：{bian.get('image', '无') if bian else '无'}
- 卦象含义：{bian.get('summary', '无') if bian else '无'}
"""

    prompt += """
## 解读要求

请按照以下结构进行解读，语言通俗易懂，同时体现传统易学的智慧：

### ① 卦象总论
解释本卦的整体含义，用大白话说明这个卦是什么情况。

### ② 具体分析（针对用户提问）
结合用户问的事情，分析当前形势。从卦象、爻位、世应的角度讲清楚。

### ③ 动爻解读（如有变卦）
如果有动爻导致变卦，分析这个变化代表的含义。变卦往往揭示事情的发展方向。

### ④ 建议与启示
给用户具体的建议，结合卦象的智慧，帮助用户做出判断。

### ⑤ 注意事项
卦象是一种参考，事在人为。用卦辞中可以引用的智慧勉励用户。

---

要求：
- 语言亲切自然，像一位智慧长者与后辈交谈
- 不要机械重复卦辞爻辞，而是解读其深意并联系用户的问题
- 结论明确，不模棱两可
- 保持积极正面，即使卦象不吉，也要给出建设性的建议"""
    
    return prompt


def call_deepseek(prompt):
    """调用DeepSeek API进行卦象解读"""
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {DEEPSEEK_API_KEY}'
    }
    
    payload = {
        'model': 'deepseek-chat',
        'messages': [
            {'role': 'system', 'content': '你是一位精通周易六爻的占卜大师，擅长用通俗易懂的语言为普通人解读卦象。你的解读深刻、诚恳、有温度。'},
            {'role': 'user', 'content': prompt}
        ],
        'temperature': 0.7,
        'max_tokens': 3000,
        'stream': False
    }
    
    import urllib.request
    import ssl
    
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(DEEPSEEK_API_URL, data=data, headers=headers, method='POST')
    
    try:
        # 尝试跳过SSL验证（适用于某些网络环境）
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        response = urllib.request.urlopen(req, context=ctx, timeout=60)
        result = json.loads(response.read().decode('utf-8'))
        
        if 'choices' in result and len(result['choices']) > 0:
            return result['choices'][0]['message']['content']
        else:
            return f"【API返回异常】{json.dumps(result, ensure_ascii=False)[:200]}"
    except Exception as e:
        return f"【抱歉，AI解读暂时不可用】{str(e)}"


# ===== 路由 =====

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/divination', methods=['POST'])
def divination():
    data = request.get_json()
    question = data.get('question', '求问运势').strip()
    
    if not question:
        question = '求问当前运势'
    
    try:
        # 起卦
        result = perform_divination()
        
        # AI解读
        prompt = build_ai_prompt(result, question)
        ai_interpretation = call_deepseek(prompt)
        
        response_data = {
            'success': True,
            'question': question,
            'yao_results': result['yao_results'],
            'ben_gua': result['ben_gua'],
            'bian_gua': result['bian_gua'],
            'has_changing': result['has_changing'],
            'changing_yao_positions': result['changing_yao_positions'],
            'upper_trigram': result['upper_trigram'],
            'lower_trigram': result['lower_trigram'],
            'ben_judgment': result['ben_details'].get('judgment', '') if result['ben_details'] else '',
            'ben_image': result['ben_details'].get('image', '') if result['ben_details'] else '',
            'ben_summary': result['ben_details'].get('summary', '') if result['ben_details'] else '',
            'ben_lines': result['ben_details'].get('lines', []) if result['ben_details'] else [],
            'bian_judgment': result['bian_details'].get('judgment', '') if result['bian_details'] else '',
            'bian_image': result['bian_details'].get('image', '') if result['bian_details'] else '',
            'bian_summary': result['bian_details'].get('summary', '') if result['bian_details'] else '',
            'interpretation': ai_interpretation
        }
        
        return jsonify(response_data)
    
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'api_key_configured': bool(DEEPSEEK_API_KEY)})


if __name__ == '__main__':
    print(f"🔥 易算 - 六爻占卜 + AI解卦")
    print(f"📡 API密钥: {'已配置 ✓' if DEEPSEEK_API_KEY else '未配置 ✗'}")
    print(f"🌐 打开浏览器访问: http://127.0.0.1:5000")
    print(f"⏹ 按 Ctrl+C 停止服务")
    app.run(host='0.0.0.0', port=5000, debug=True)
