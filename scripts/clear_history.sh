#!/bin/bash
# 清空测试和审查历史记录

PROJECT_DIR="/home/fair_review"

echo "========================================"
echo "  清空历史记录"
echo "========================================"
echo ""

# 清空测试历史
echo "清空测试历史..."
cat > "$PROJECT_DIR/streamlit_data/test_history.json" << 'EOF'
[]
EOF
echo "✅ 测试历史已清空"

# 清空审查历史
echo "清空审查历史..."
cat > "$PROJECT_DIR/streamlit_data/review_history.json" << 'EOF'
[]
EOF
echo "✅ 审查历史已清空"

echo ""
echo "========================================"
echo "  完成！"
echo "========================================"
