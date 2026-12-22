// Opt-in lab only. Collapse nested half-lines in fragment masks. Keep one
// original comparison, never complement it (unordered inputs fail both).
if (mShaderType == GL_FRAGMENT_SHADER && mShaderVersion == 100)
{
    auto sameHighp = [](TIntermTyped *a, TIntermTyped *b) {
        auto *x = a->getAsSymbolNode();
        auto *y = b->getAsSymbolNode();
        return x && y && &x->variable() == &y->variable() &&
               x->isScalar() && x->getBasicType() == EbtFloat &&
               x->getPrecision() == EbpHigh;
    };
    auto simplifyMask = [&](TIntermBinary *gate) -> TIntermBinary * {
        if (!gate || (gate->getOp() != EOpLogicalAnd && gate->getOp() != EOpLogicalOr))
            return nullptr;
        auto *a = gate->getLeft()->getAsBinaryNode();
        auto *b = gate->getRight()->getAsBinaryNode();
        if (!a || !b || !sameHighp(a->getLeft(), b->getLeft()))
            return nullptr;
        auto direction = [](TOperator op) {
            if (op == EOpGreaterThan || op == EOpGreaterThanEqual)
                return 1;
            if (op == EOpLessThan || op == EOpLessThanEqual)
                return -1;
            return 0;
        };
        int dir = direction(a->getOp());
        if (!dir || dir != direction(b->getOp()))
            return nullptr;

        // Never remove a distinct uniform or evaluate a call, texture sample,
        // derivative or mutation fewer times. Limit constants to small exact
        // binary fractions, avoiding subnormal flush and precision differences.
        int order = 0;
        if (!sameHighp(a->getRight(), b->getRight()))
        {
            auto *x = a->getRight()->getAsConstantUnion();
            auto *y = b->getRight()->getAsConstantUnion();
            auto exact = [](TIntermConstantUnion *v) {
                if (!v || !v->isScalar() || v->getBasicType() != EbtFloat)
                    return false;
                float f = v->getFConst(0);
                return f == 0.0f || f == 0.25f || f == 0.5f || f == 0.75f || f == 1.0f;
            };
            if (!exact(x) || !exact(y))
                return nullptr;
            order = (x->getFConst(0) > y->getFConst(0)) -
                    (x->getFConst(0) < y->getFConst(0));
        }
        bool aNarrower = order ? order == dir :
            (a->getOp() == EOpGreaterThan || a->getOp() == EOpLessThan);
        return aNarrower == (gate->getOp() == EOpLogicalAnd) ? a : b;
    };
    TIntermSequence pending;
    pending.push_back(root);
    while (!pending.empty())
    {
        auto *node = pending.back();
        pending.pop_back();
        if (node->getAsTernaryNode() || node->getAsIfElseNode())
        {
            auto *gate = node->getChildNode(0)->getAsBinaryNode();
            auto *keep = simplifyMask(gate);
            if (keep && node->replaceChildNode(gate, keep))
                fprintf(stderr, "FF_CEF_AUTO_PREDICATE: collapsed threshold pair\n");
        }
        for (size_t i = 0; i < node->getChildCount(); ++i)
            pending.push_back(node->getChildNode(i));
    }
}
