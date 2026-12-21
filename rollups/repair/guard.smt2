; Hand transcription for ordered.patch on Rust 6f1c7ee. No compiler translation.
(set-logic QF_BV)
(define-sort Span () (_ BitVec 64))
(define-sort Pos () (_ BitVec 32))
(define-sort Ctxt () (_ BitVec 16))
(define-fun inline ((x Span)) Bool (= ((_ extract 63 63) x) #b0))
(define-fun lo ((x Span)) Pos ((_ extract 31 0) x))
(define-fun len ((x Span)) Pos ((_ zero_extend 17) ((_ extract 62 48) x)))
(define-fun ctx ((x Span)) Ctxt ((_ extract 47 32) x))
(define-fun hi ((x Span)) Pos (bvadd (lo x) (len x)))
(define-fun valid ((x Span)) Bool (=> (inline x) (bvule (lo x) (hi x))))
(define-fun fits ((n Pos)) Bool (bvule n #x00007fff))
(define-fun pack ((l Pos) (n Pos) (c Ctxt)) Span
    (concat #b0 (concat ((_ extract 14 0) n) (concat c l))))
(declare-const a Span)
(declare-const b Span)
; One shared arbitrary return for the untouched slow call on this exact pair.
(declare-const slow Span)
(assert (and (valid a) (valid b)))

; Original Span::to, including the check in InlineCtxt::try_new_span.
(define-fun lower () Pos (ite (bvult (lo a) (lo b)) (lo a) (lo b)))
(define-fun upper () Pos (ite (bvugt (hi a) (hi b)) (hi a) (hi b)))
(define-fun width () Pos (bvsub upper lower))
(define-fun compatible () Bool (and (inline a) (inline b) (= (ctx a) (ctx b))))
(define-fun original-fast () Bool (and compatible (fits width)))
(define-fun original () Span (ite original-fast (pack lower width (ctx a)) slow))

; Ordered call-site specialization.
(define-fun root-pair () Bool
    (and (inline a) (inline b) (= (ctx a) #x0000) (= (ctx b) #x0000)))
(define-fun ordered () Bool (bvule (lo a) (lo b)))
(define-fun extent () Pos (bvsub (hi b) (lo a)))
(define-fun encloses () Bool (bvule (len a) extent))
(define-fun guard () Bool (and root-pair ordered encloses (fits extent)))
(define-fun short () Span (pack (lo a) extent #x0000))
(define-fun proposed () Span (ite guard short original))

; 1. Distinct ordered inputs can reach the new return.
(push 1)
(assert (and guard (bvult (lo a) (lo b)) (bvult (hi a) (hi b))))
(check-sat)
(pop 1)
; 2. No unsigned underflow in the new subtraction when reached.
(push 1)
(assert (and root-pair ordered (bvult (hi b) (lo a))))
(check-sat)
(pop 1)
; 3. An early return never bypasses the original slow call.
(push 1)
(assert (and guard (not original-fast)))
(check-sat)
(pop 1)
; 4. The packed result is the same for all admissible inputs.
(push 1)
(assert (distinct original proposed))
(check-sat)
(pop 1)
; 5. Mutation: omit enclosure, producing a shorter interval.
(push 1)
(assert (and root-pair ordered (fits extent) original-fast (distinct short original)))
(check-sat)
(pop 1)
; 6. Mutation: omit start order, without relying on underflow.
(push 1)
(assert (and root-pair encloses (bvule (lo a) (hi b)) (fits extent)
             original-fast (distinct short original)))
(check-sat)
(pop 1)
; 7. Mutation: discard an equal, nonzero context.
(push 1)
(assert (and compatible ordered encloses (fits extent) original-fast (distinct short original)))
(check-sat)
(pop 1)
; 8. Mutation: truncate an unrepresentable length. Compare to the
; mathematical hull here, without using the arbitrary value of slow.
(push 1)
(assert (and root-pair ordered encloses (not (fits extent)) (distinct (len short) width)))
(check-sat)
(pop 1)
