import torch, os, re
import math
from transformers import AutoTokenizer, BertForTokenClassification
model_path = "./chunk_model"
# 如果是相对路径，相对于fair_review_v1目录解析
if not os.path.isabs(model_path):
    # 获取当前文件所在目录（core目录）
    current_dir = os.path.dirname(os.path.abspath(__file__))
    # 获取fair_review_v1目录
    fair_review_dir = os.path.dirname(current_dir)
    fair_review_dir = os.path.join(fair_review_dir, '../')
    # 拼接模型路径
    model_path = os.path.join(fair_review_dir, model_path.lstrip('./'))

# 检查本地模型是否存在
if not os.path.exists(model_path) or not os.listdir(model_path):
    raise FileNotFoundError(
        f"本地BERT模型不存在: {model_path}\n"
        f"请确保模型文件存在"
    )

device = "cpu"

tokenizer = AutoTokenizer.from_pretrained(
                    model_path,
                    padding_side="right",
                    model_max_length=512,
                    trust_remote_code=True,
                    local_files_only=True,
                )

model = BertForTokenClassification.from_pretrained(
                    model_path,
                    local_files_only=True).to(device)

model.eval()

def split_text_by_model(text: str, prob_threshold=0.65) -> list[str]:
    MAX_TOKENS = 512
    tokens = tokenizer(text, return_tensors="pt", truncation=False)
    input_ids = tokens["input_ids"]

    CLS = input_ids[:, 0].unsqueeze(0)
    SEP = input_ids[:, -1].unsqueeze(0)
    input_ids = input_ids[:, 1:-1]

    split_str_poses = []
    windows_start = 0
    windows_end = 0
    logits_threshold = math.log(1 / prob_threshold - 1)

    while windows_end <= input_ids.shape[1]:
        windows_end = windows_start + MAX_TOKENS - 2
        ids = torch.cat((CLS, input_ids[:, windows_start:windows_end], SEP), 1)
        ids = ids.to(model.device)

        with torch.no_grad():
            output = model(
                input_ids=ids,
                attention_mask=torch.ones(1, ids.shape[1], device=model.device),
            )

        logits = output["logits"][:, 1:-1, :]
        chunk_decision = logits[:, :, 1] > (logits[:, :, 0] - logits_threshold)
        greater_rows_indices = torch.where(chunk_decision)[1].tolist()

        if len(greater_rows_indices) > 0 and not (greater_rows_indices[0] == 0 and len(greater_rows_indices) == 1):
            split_str_pos = [
                tokens.token_to_chars(sp + windows_start + 1).start
                for sp in greater_rows_indices
                if sp > 0
            ]
            split_str_poses += split_str_pos
            windows_start = greater_rows_indices[-1] + windows_start
        else:
            windows_start = windows_end

    substrings = [
        text[i:j] for i, j in zip([0] + split_str_poses, split_str_poses + [len(text)])
    ]
    small_chunks = [s.strip() for s in substrings if s.strip()]
    big_chunks = aggregate_chunks(small_chunks, 300) # 加入聚合功能
    return big_chunks


def split_text_custom_headers(text: str) -> list[str]:
    """
    1. 去除水平空格
    2. 将连续换行符合并为单个 \n
    3. 根据指定的8种规则进行切分
    """
    if not text:
        return []

    # --- 步骤 1: 清洗数据 ---

    # 1.1 删除所有水平空白符 (空格、Tab、全角空格等)
    # 注意：这里不包含 \n，所以换行符还在
    clean_text = re.sub(r"[ \t\r\f\v\u3000]+", "", text)

    # 1.2 将连续的换行符合并为一个
    # \n+ 表示匹配一个或多个换行符，替换成单一个 \n
    clean_text = re.sub(r"\n+", "\n", clean_text)

    # 1.3 补一个前导换行，确保第一行如果是标题也能被匹配
    # 先 strip 防止首尾本来就有换行导致重复
    clean_text = "\n" + clean_text.strip()

    # --- 步骤 2: 定义正则 ---

    # \d{1,2} : 匹配 1-99
    num_pattern = r"(?:\d{1,2}|[一二三四五六七八九十]+)"

    # 规则 1: '第'字头 (如: 第1, 第1、)
    pattern_di = f"第{num_pattern}[、]?"

    # 规则 2: 括号包裹 (如: (1), （1）)
    pattern_parens = f"[(（]{num_pattern}[)）]"

    # 规则 3: 数字+强制后缀 (如: 1. 1、 1) 1）)
    pattern_suffix = rf"{num_pattern}[)）\.、]"

    # 组合正则 (Lookahead 断言)
    final_pattern = f"(?=\n(?:{pattern_di}|{pattern_parens}|{pattern_suffix}))"

    # --- 步骤 3: 执行切分 ---
    chunks = re.split(final_pattern, clean_text)

    return [chunk.strip() for chunk in chunks if chunk.strip()]


def split_text(text: str) -> list[str]:
    """
    通用切分函数，使用自定义规则切分
    """
    return split_text_custom_headers(text)


# --- 测试代码 ---
if __name__ == "__main__":
    # 测试用例：包含大量的空行和空格
    test_str = """


    (1)    第一点（前面有很多空行）

    这里是正文。



    2. 第二点（前面有三个空行）
    这里是正文。

    3、 第三点（前面有空格混杂换行）

    8 纯数字（不会被切分，会紧跟在第三点后面）

    """

    results = split_text_custom_headers(test_str)

    print(f"共切分出 {len(results)} 段：\n")
    for i, chunk in enumerate(results):
        # 使用 repr() 打印，可以直观看到 \n 是否被合并了
        print(f"--- Chunk {i + 1} ---")
        print(chunk)


def aggregate_chunks(small_chunks: list[str], target_size: int) -> list[str]:
    """
    将小块聚合为指定字数的大块
    
    Args:
        small_chunks: 小块文本列表
        target_size: 目标聚合字数（字符数）
    
    Returns:
        聚合后的文本块列表
    
    Example:
        >>> small_chunks = ["第一段内容", "第二段内容", "第三段内容"]
        >>> big_chunks = aggregate_chunks(small_chunks, 20)
        >>> print(big_chunks)
        ['第一段内容\n第二段内容', '第三段内容']
    """
    if not small_chunks:
        return []
    
    if target_size <= 0:
        raise ValueError("target_size 必须大于 0")
    
    big_chunks = []
    current_chunks = []
    current_length = 0
    
    for chunk in small_chunks:
        chunk_length = len(chunk)
        
        # 如果当前大块加上新小块会超过目标大小，且当前大块不为空，则开始新大块
        if current_length + chunk_length >= target_size and current_chunks:
            # 将当前累积的小块合并为一个大块
            big_chunks.append("\n".join(current_chunks))
            current_chunks = []
            current_length = 0
        
        # 添加当前小块到累积列表
        current_chunks.append(chunk)
        current_length += chunk_length
    
    # 添加最后一个大块（如果有内容）
    if current_chunks:
        big_chunks.append("\n".join(current_chunks))
    
    return big_chunks
