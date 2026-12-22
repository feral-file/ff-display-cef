// Insert after parsing and before ANGLE's normal validation and simplification.
// ffPureBound(value, bound, minimum) is an explicit producer contract:
// identity function, side-effect-free evaluation, padded finite range, no
// observable depth, stencil, query or derivative effects on zero-alpha draws.
if (mShaderType == GL_FRAGMENT_SHADER && mShaderVersion == 100 && !parseContext.hasDiscard())
{
    auto scalar = [](TIntermTyped *v) {
        return v && v->isScalar() && v->getBasicType() == EbtFloat &&
               v->getPrecision() == EbpHigh;
    };
    auto init = [](TIntermNode *node) -> TIntermBinary * {
        auto *decl = node->getAsDeclarationNode();
        if (!decl || decl->getChildCount() != 1)
            return nullptr;
        auto *assign = decl->getChildNode(0)->getAsBinaryNode();
        return assign && assign->getOp() == EOpInitialize ? assign : nullptr;
    };
    auto specialize = [&](TIntermBlock *body) {
        if (!body || body->getChildCount() != 3)
            return;
        auto *input = init(body->getChildNode(0));
        auto *value = init(body->getChildNode(1));
        auto *output = body->getChildNode(2)->getAsBinaryNode();
        if (!input || !value || !output || output->getOp() != EOpAssign ||
            output->getLeft()->getQualifier() != EvqFragColor)
            return;
        auto *x = input->getLeft()->getAsSymbolNode();
        auto *y = value->getLeft()->getAsSymbolNode();
        auto *quotient = value->getRight()->getAsBinaryNode();
        auto *rgba = output->getRight()->getAsAggregate();
        if (!scalar(x) || !scalar(y) || !quotient || quotient->getOp() != EOpDiv ||
            !rgba || rgba->getOp() != EOpConstruct || rgba->getChildCount() != 2)
            return;
        auto *product = quotient->getLeft()->getAsBinaryNode();
        auto *divisor = quotient->getRight()->getAsSymbolNode();
        auto *alpha = rgba->getChildNode(1)->getAsTernaryNode();
        if (!alpha || !scalar(divisor) || divisor->getQualifier() != EvqUniform ||
            !product || product->getOp() != EOpMul)
            return;
        auto *zero = alpha->getFalseExpression()->getAsConstantUnion();
        auto *gate = alpha->getCondition()->getAsBinaryNode();
        if (!zero || !zero->isScalar() || zero->getBasicType() != EbtFloat ||
            zero->getFConst(0) != 0.0f || !gate ||
            (gate->getOp() != EOpGreaterThanEqual && gate->getOp() != EOpGreaterThan))
            return;
        auto *threshold = gate->getRight()->getAsSymbolNode();
        auto *sum = gate->getLeft()->getAsBinaryNode();
        auto same = [](TIntermTyped *a, TIntermSymbol *b) {
            auto *s = a->getAsSymbolNode();
            return s && &s->variable() == &b->variable();
        };
        if (!scalar(threshold) || threshold->getQualifier() != EvqUniform || !sum ||
            (sum->getOp() != EOpAdd && sum->getOp() != EOpSub) ||
            !same(sum->getLeft(), x) || !same(sum->getRight(), y) ||
            !same(product->getRight(), x))
            return;
        auto *call = product->getLeft()->getAsAggregate();
        if (!call || !scalar(call) || call->getOp() != EOpCallFunctionInAST ||
            !call->getFunction() || call->getFunction()->name() != "ffPureBound" ||
            call->getChildCount() != 3)
            return;
        auto *bound = call->getChildNode(1)->getAsConstantUnion();
        auto *low = call->getChildNode(2)->getAsConstantUnion();
        if (!bound || !low || !bound->isScalar() || !low->isScalar() ||
            bound->getBasicType() != EbtFloat || low->getBasicType() != EbtFloat ||
            !(bound->getFConst(0) > 0 && bound->getFConst(0) < 1e20f) ||
            !(low->getFConst(0) >= 0 && low->getFConst(0) < 1e20f))
            return;
        auto num = [](float v) { return CreateFloatNode(v, EbpHigh); };
        auto *ratio = new TIntermBinary(EOpDiv, num(bound->getFConst(0)), divisor->deepCopy());
        auto *factor = new TIntermBinary(EOpAdd, num(1), ratio);
        auto *upper = new TIntermBinary(EOpMul, x->deepCopy(), factor);
        auto *test = new TIntermBinary(EOpLessThan, upper, threshold->deepCopy());
        auto *positive = new TIntermBinary(EOpGreaterThan, divisor->deepCopy(), num(0));
        auto *valid = new TIntermBinary(EOpGreaterThanEqual, x->deepCopy(), num(low->getFConst(0)));
        auto *domain = new TIntermBinary(EOpLogicalAnd, positive, valid);
        auto *skip = new TIntermBinary(EOpLogicalAnd, domain, test);
        auto *kill = new TIntermBlock();
        kill->appendStatement(new TIntermBranch(EOpKill, nullptr));
        body->insertStatement(1, new TIntermIfElse(skip, kill, nullptr));
        mMetadataFlags[MetadataFlags::HasDiscard] = true;
        fprintf(stderr, "FF_CEF_BOUNDED_ALPHA: AST specialization\n");
    };
    for (auto *statement : *root->getSequence())
    {
        auto *def = statement->getAsFunctionDefinition();
        if (def && def->getFunction()->isMain())
            specialize(def->getBody());
    }
}
