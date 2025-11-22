import os
import json
import random
import re
import logging

import openai
import tiktoken

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- 讀寫工具 ----------
def read_json(file):
    with open(file, "r", encoding="utf8") as f:
        return json.load(f)

def write_json(file, data, indent=2):
    with open(file, "w", encoding="utf8") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)

def read_txt(file):
    with open(file, "r", encoding="utf8") as f:
        return f.read()

# ---------- GPT Helper ----------
class GPT:
    def __init__(self, model):
        self.model = model
        self.tokenizer = tiktoken.encoding_for_model(self.model)
    def get_specific_tokens_model(self, text_in, out_tokens):
        in_token_list = self.tokenizer.encode(text_in)
        in_tokens = len(in_token_list)
        tokens = in_tokens + out_tokens

        for candidate, max_tokens in self.model_candidate_tokens.get(self.model, {}).items():
            if max_tokens >= tokens:
                break
        else:
            candidate = ""

        return in_tokens, candidate
    def run_gpt(self, prompt, out_tokens=100):
        logger.info("GPT 正在生成回應...")
        completion = openai.ChatCompletion.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            n=1
        )
        return completion.choices[0].message.content

# ---------- 遊戲狀態 ----------
class State:
    def __init__(self, save_file):
        self.save_file = save_file
        self.log = ""
        self.final_girl = ""
        self.affection = {}
        #self.max_affection = 10
        self.effort = 0
        self.max_effort = 10
        self.ended = False
    
    def save(self):
        data = {
            "log": self.log,
            "final_girl": self.final_girl,
            "affection": self.affection,
            "effort": self.effort,
            "ended": self.ended
        }
        write_json(self.save_file, data)
    
    def load(self):
        data = read_json(self.save_file)
        self.log = data["log"]
        self.final_girl = data["final_girl"]
        self.affection = data["affection"]
        self.effort = data["effort"]
        self.ended = data["ended"]

# ---------- 遊戲主程式 ----------
class Game:
    def __init__(self, config_file):
        config = read_json(config_file)
        self.static_dir = os.path.join(*config["static_dir"])
        self.state_dir = os.path.join(*config["state_dir"])
        self.output_dir = os.path.join(*config["output_dir"])
        os.makedirs(self.state_dir, exist_ok=True)
        os.makedirs(self.output_dir, exist_ok=True)
        
        self.gpt = GPT(config["model"])
        self.girl_data = {}
        self.user_prompt = {}
        
        # 讀女生資料
        girl_dir = os.path.join(self.static_dir, "girl")
        for f in os.listdir(girl_dir):
            if f.endswith(".json"):
                girl_name = f[:-5]
                self.girl_data[girl_name] = read_json(os.path.join(girl_dir, f))
        
        # 讀提示文字
        prompt_dir = os.path.join(self.static_dir, "user_prompt")
        for f in os.listdir(prompt_dir):
            if f.endswith(".txt"):
                key = f[:-4]
                self.user_prompt[key] = read_txt(os.path.join(prompt_dir, f))
        
        # 初始化 state
        self.state = State(os.path.join(self.state_dir, "save_1.json"))
        if os.path.exists(self.state.save_file):
            self.state.load()
    
    # ---------- 開始遊戲 ----------
    def start(self):
        print(self.user_prompt.get("start",""))
        while True:
            choice = input("選擇: ")
            if choice == "1":
                self.new_game()
                break
            elif choice == "2":
                self.state.load()
                break
        self.run_loop()
    
    def new_game(self):
        print("可追求女生列表：\n")

        # 顯示每位女生的名字 & 簡介
        for i, key in enumerate(self.girl_data.keys()):
            girl = self.girl_data[key]
            print(f"({i+1}) {girl['name']}")
            print(f"    簡介：{girl.get('description', '（無介紹）')}\n")

        # 玩家選擇女生
        while True:
            sel = input("請輸入要追求的女生編號：")
            if sel.isdigit() and 1 <= int(sel) <= len(self.girl_data):
                chosen_key = list(self.girl_data.keys())[int(sel)-1]
                self.state.final_girl = chosen_key
                self.state.affection[chosen_key] = 0
                self.state.effort = 0
                break
            else:
                print("輸入錯誤，請重新輸入有效編號。")

        print(f"\n你決定追求 {self.girl_data[self.state.final_girl]['name']}！祝你幸運！")
        self.state.ended = False
        self.state.save()

    
    # ---------- 遊戲迴圈 ----------
    def run_loop(self):
        while not self.state.ended:
            print("\n行動列表：")
            print("(1) 觸發事件")
            print("(2) 互動")
            print("(3) 查看所有女生資料")
            print("(4) 離開遊戲")
            action = input("選擇行動：")
            if action == "1":
                self.trigger_event()
            elif action == "2":
                self.interact()
            elif action == "3":
                self.view_girls()
            elif action == "4":
                break
            self.check_end()

    def ask_gpt(self, prompt):
        try:
            logger.info("GPT 正在生成回應...")
            response = openai.ChatCompletion.create(
                model=self.gpt.model,
                messages=[
                    {"role": "system", "content": "你是戀愛遊戲中的女生角色，負責用自然的語氣敘述故事，不進行情緒判斷。"},
                    {"role": "user", "content": prompt}
                ]
            )
            return response.choices[0].message["content"]
        except Exception as e:
            logger.error(f"GPT 錯誤：{e}")
            return "（GPT 回應錯誤，請稍後再試）"

    def explain_reaction(self, girl, user_input, delta):
        gdata = self.girl_data[girl]
        prompt = f"""
        女生個性：{gdata['personality']}
        興趣：{gdata.get('details', {})}
        喜歡的事情：{gdata.get('likes', {})}
        不喜歡的事情：{gdata.get('dislikes', {})}

        玩家剛剛做了這件事：「{user_input}」，導致女生好感度沒有改變。
        請用女生個性、喜歡的事情、不喜歡的事情，並結合玩家行為解釋為什麼女生沒有特別開心，但也沒有失望。
        回答要簡短，不要明確指出女生的個性及喜好。
        """
        return self.ask_gpt(prompt)
    
    def explain_negative_reaction(self, girl, user_input, delta):
        gdata = self.girl_data[girl]
        prompt = f"""
        女生個性：{gdata['personality']}
        興趣：{gdata.get('details', {})}
        不喜歡的事情：{gdata.get('dislikes', {})}

        玩家剛剛做了這件事：「{user_input}」，導致女生好感度下降 {delta} 分。
        請用女生的個性、興趣、不喜歡的事情，生成劇情解釋為什麼她不高興，並指出玩家行為觸碰到她不喜歡的點。
        回答要簡短，不要明確指出女生的個性及喜好。
        """
        return self.ask_gpt(prompt)

    def explain_positive_reaction(self, girl, user_input, delta):
        gdata = self.girl_data[girl]

        prompt = f"""
        女生個性：{gdata['personality']}
        興趣：{gdata.get('details',{})}
        喜歡的事情：{gdata.get('likes', {})}
        玩家剛剛做了這件事：「{user_input}」。導致女生好感度上升 {delta} 分。
        請結合女生的個性、興趣、喜歡的事情，簡短說明為什麼造成好感度上升。
        不要明確指出女生的個性及喜好。

        """
        return self.ask_gpt(prompt)

    def analyze_personality_fit(self, girl, user_input):
        """
        用 GPT 分析玩家輸入是否符合女生個性
        回傳分數調整
        """
        gdata = self.girl_data[girl]
        prompt = f"""
    女生個性：{gdata['personality']}
    玩家對她說：「{user_input}」
    請判斷這樣的行為是否會讓她覺得開心，給出建議分數調整：
    - 如果行為符合她個性，+3~+5
    - 如果行為不符合她個性，-1~-3
    請只回傳一個數字。
    """
        try:
            result = self.ask_gpt(prompt)
            score_adjust = int(re.findall(r"-?\d+", result)[0])
            return score_adjust
        except:
            return 0


    def evaluate_reaction(self, girl, user_input, mode):
        """
        根據女生個性與玩家輸入，計算好感度變化
        """
        gdata = self.girl_data[girl]
        personality = gdata["personality"]

        # base_modifier 直接用 personality 的親和度初始化
        score = gdata["base_score"]


        # AI 分析玩家輸入是否符合女生個性
        score += self.analyze_personality_fit(girl, user_input)

        # 根據模式可額外調整分數
        if mode == "event":
            # 事件模式：通常扣分會大一點
            score = max(min(score, 5), -5)
        else:
            # 互動模式：通常加分小，扣分也小
            score = max(min(score, 2), -3)

        return score


    def trigger_event(self):
        girl = self.state.final_girl

        events = [
            "她完全不講話，不知道是心情不好還是在生氣",
            "她說她看到你跟其他女生玩在一起",
            "他拒絕了你的邀約，你想怎麼回應？",
            "她在訊息裡回得很慢，而且語氣有點敷衍。",
            "你靠近她時，她刻意往旁邊移了一步。",
            "她跟你說她想減肥，然後拿著甜點問你要不要一起吃。",
            "約好一起吃飯但是你不小心讓她等太久，她看起來有點生氣。",
            "她今天特別打扮，看到你時有點害羞",
            "她主動靠近你，問你明天有沒有空",
            "她今天完全沒有主動找你",
            "她覺得你在忽略她的感受",
        ]
        event = random.choice(events)
        print("\n事件：", event)

        reply = input("你的應對：")

        # 依據女生個性計算反應
        delta = self.evaluate_reaction(girl, reply, mode="event")
        self.state.affection[girl] += delta

        # 顯示好感度變化
        print(f"\n好感度變化：{delta:+d} → {self.state.affection[girl]}")

        # 如果扣分，生成女生心理解釋
        if delta < 0:
            explanation = self.explain_negative_reaction(girl, reply, delta)
            print("女生心裡想：", explanation)
        elif delta > 0:
            explanation = self.explain_positive_reaction(girl, reply, delta)
            print("女生心裡想：", explanation)
        elif delta == 0:
            explanation = self.explain_reaction(girl, reply, delta)
            print("女生心裡想：", explanation)

        # 增加付出值
        self.state.effort += 2
        print(f"付出值增加 +2 → {self.state.effort}")

        self.state.save()


    # ---------- 互動 ----------
    def interact(self):
        girl = self.state.final_girl

        action = input("你想做什麼互動（如：送禮、聊天、關心她）？ ")

        if len(action) < 2:
            print("請至少輸入兩個字")
            return

        # 評分
        delta = self.evaluate_reaction(girl, action, mode="interaction")
        self.state.affection[girl] += delta

        # 顯示好感度變化
        print(f"\n好感度變化：{delta:+d} → {self.state.affection[girl]}")

        # 扣分時生成解釋
        if delta < 0:
            explanation = self.explain_reaction(girl, action, delta)
            print("女生心裡想：", explanation)
        elif delta > 0:
            explanation = self.explain_positive_reaction(girl, action, delta)
            print("女生心裡想：", explanation)

        # 增加付出值
        self.state.effort += 1
        print(f"付出值增加 +1 → {self.state.effort}")

        self.state.save()

    
    # ---------- 查看女生資料 ----------
    def view_girls(self):
        for girl, gdata in self.girl_data.items():
            print(f"{gdata['name']} - {gdata['description']}")
            if girl != self.state.final_girl:
                self.state.affection[self.state.final_girl] -= 2
                print("偷看其他女生，好感度下降")
        self.state.save()
    
    def generate_good_ending_summary(self):
        ending_file = os.path.join(self.static_dir, "user_prompt","ending.txt")
        ending_text = read_txt(ending_file)

        # 組成 GPT prompt
        prompt = f"""
    以下是遊戲結局：
    {ending_text}

    請生成一段簡短的故事概述，描述玩家和女生從遊戲開始到結局的主要互動與情節，語氣溫馨、輕鬆。
    只需三到五句話。
    """

        # 呼叫 GPT
        summary = self.ask_gpt(prompt)
        print("\n=== 故事情節概述 ===")
        print(summary)
        print("=====================")

    def generate_bad_ending_summary(self):
            ending_file = os.path.join(self.static_dir, "user_prompt","bad_ending.txt")
            ending_text = read_txt(ending_file)

            # 組成 GPT prompt
            prompt = f"""
        以下是遊戲結局：
        {ending_text}

        請生成一段簡短的故事概述，描述玩家和女生從遊戲開始到結局的主要互動與情節。
        只需三到五句話。
        """

            # 呼叫 GPT
            summary = self.ask_gpt(prompt)
            print("\n=== 故事情節概述 ===")
            print(summary)
            print("=====================")


    # ---------- 結束檢查 ----------
    def check_end(self):
        girl = self.state.final_girl

        if self.state.affection.get(girl, 0) >= 20:
            # 讀結局文字
            ending_file = os.path.join(self.static_dir, "user_prompt", "ending.txt")
            ending_text = read_txt(ending_file)
            ending_text = ending_text.replace("teacher", self.girl_data[girl]['name'])
            self.state.log += "\n" + ending_text
            input(ending_text + "\n(按換行生成摘要)... ")

            # 生成短篇摘要
            story = re.sub(r"\n+", "\n", self.state.log).strip()
            instruction = "將這個故事精簡為三到五句話的短篇故事，語氣溫馨輕鬆。"
            while True:
                gpt_in = f"{story}\n\n{instruction}"
                summary = self.ask_gpt(gpt_in)
                if summary:
                    break
                story = story[:-100]

            summary = re.sub(r"\n+", "\n", summary).strip()

            # 輸出到檔案
            summary_file = os.path.join(self.output_dir, "ending_summary.txt")
            with open(summary_file, "w", encoding="utf8") as f:
                f.write(summary)

            input(f"\n\n故事摘要：\n{summary}\n\n(按換行繼續)... ")

            self.state.ended = True
            self.state.save()

        elif self.state.effort >= self.state.max_effort:
            # 讀壞結局文字
            ending_file = os.path.join(self.static_dir, "user_prompt", "bad_ending.txt")
            ending_text = read_txt(ending_file)
            ending_text = ending_text.replace("teacher", self.girl_data[girl]['name'])
            self.state.log += "\n" + ending_text
            input(ending_text + "\n(按換行生成摘要)... ")

            # 生成短篇摘要
            story = re.sub(r"\n+", "\n", self.state.log).strip()
            instruction = "將這個故事精簡為三到五句話的短篇故事，語氣溫馨輕鬆。"
            while True:
                gpt_in = f"{story}\n\n{instruction}"
                summary = self.ask_gpt(gpt_in)
                if summary:
                    break
                story = story[:-100]

            summary = re.sub(r"\n+", "\n", summary).strip()

            # 輸出到檔案
            summary_file = os.path.join(self.output_dir, "ending_summary.txt")
            with open(summary_file, "w", encoding="utf8") as f:
                f.write(summary)

            input(f"\n\n故事摘要：\n{summary}\n\n(按換行繼續)... ")

            self.state.ended = True
            self.state.save()

    

# ---------- 主程式 ----------
def main():
    openai.api_key = input("OpenAI API Key: ")
    game = Game("config.json")
    game.start()

if __name__ == "__main__":
    main()
