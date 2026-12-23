# Answer key for Equation Diff

Made from `answer_key.toml` by `python -m evaluation.answer_key`. Do not edit it here.

To check it, open each paper at the algorithm named below and compare the equations and the answers. The 21 pairs at the end follow from those answers.

Every answer is about the algorithm exactly as printed, not about what the text around it or later code does.

## Adam

[arXiv 1412.6980v9](https://arxiv.org/pdf/1412.6980v9#page=2), page 2, Algorithm 1

| Line | Equation |
| --- | --- |
| `g` | $g_{t} \leftarrow\nabla_{\theta} f_{t} (\theta_{t - 1} )$ |
| `m` | $m_{t} \leftarrow\beta_{1} \cdot m_{t - 1} + (1 - \beta_{1} ) \cdot g_{t}$ |
| `v` | $v_{t} \leftarrow\beta_{2} \cdot v_{t - 1} + (1 - \beta_{2} ) \cdot g_{t}^{2}$ |
| `m_hat` | $\hat{m}_{t} \leftarrow m_{t} / (1 - \beta_{1}^{t} )$ |
| `v_hat` | $\hat{v}_{t} \leftarrow v_{t} / (1 - \beta_{2}^{t} )$ |
| `update` | $\theta_{t} \leftarrow\theta_{t - 1} - \alpha\cdot\hat{m}_{t} / (\sqrt{\hat{v}_{t}} + \epsilon)$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **g²** | `v` |
| Is the moving average of the gradient corrected for its start at zero? | **yes** | `m_hat` |
| Is the second moving average corrected for its start at zero? | **yes** | `v_hat` |
| Is the largest second average so far used, instead of the current one? | **no** | `update` |
| Is a small constant ε added to the square root in the update? | **yes** | `update` |
| Is ε added inside the second moving average? | **no** | `v` |
| Does the update use a separate mix of m and the gradient, instead of m? | **no** | `update` |
| Does the update use only the sign of its direction? | **no** | `update` |
| Is there a weight decay term (λ times the parameters)? | **no** | `update` |
| Is the update scaled per layer by norms? | **no** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **no** | `update` |
| Are the parameters projected onto an allowed set? | **no** | `update` |
| How is the step size written? | **constant** | `update` |
| Can the decay rate of m change from step to step? | **no** | `m` |

## AdamW

[arXiv 1711.05101v3](https://arxiv.org/pdf/1711.05101v3#page=3), page 3, Algorithm 2, the green parts (AdamW)

| Line | Equation |
| --- | --- |
| `g` | $\boldsymbol{g}_t \leftarrow \nabla f_t(\boldsymbol{\theta}_{t-1})$ |
| `m` | $\boldsymbol{m}_t \leftarrow \beta_1 \boldsymbol{m}_{t-1} + (1 - \beta_1) \boldsymbol{g}_t$ |
| `v` | $\boldsymbol{v}_t \leftarrow \beta_2 \boldsymbol{v}_{t-1} + (1 - \beta_2) \boldsymbol{g}^2_t$ |
| `m_hat` | $\hat{\boldsymbol{m}}_t \leftarrow \boldsymbol{m}_t/(1 - \beta_1^t)$ |
| `v_hat` | $\hat{\boldsymbol{{v}}}_t \leftarrow \boldsymbol{v}_t/(1 - \beta_2^t)$ |
| `schedule` | $\eta_t \leftarrow \text{SetScheduleMultiplier}(t)$ |
| `update` | $\boldsymbol{\theta}_t \leftarrow \boldsymbol{\theta}_{t-1} - \eta_t \left( \alpha \hat{\boldsymbol{m}}_t / (\sqrt{\hat{\boldsymbol{v}}_t} + \epsilon) {\displaystyle + \lambda\boldsymbol{\theta}_{t-1}} \right)$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **g²** | `v` |
| Is the moving average of the gradient corrected for its start at zero? | **yes** | `m_hat` |
| Is the second moving average corrected for its start at zero? | **yes** | `v_hat` |
| Is the largest second average so far used, instead of the current one? | **no** | `update` |
| Is a small constant ε added to the square root in the update? | **yes** | `update` |
| Is ε added inside the second moving average? | **no** | `v` |
| Does the update use a separate mix of m and the gradient, instead of m? | **no** | `update` |
| Does the update use only the sign of its direction? | **no** | `update` |
| Is there a weight decay term (λ times the parameters)? | **yes** | `update` |
| Is the update scaled per layer by norms? | **no** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **no** | `update` |
| Are the parameters projected onto an allowed set? | **no** | `update` |
| How is the step size written? | **constant times a schedule** | `schedule`, `update` |
| Can the decay rate of m change from step to step? | **no** | `m` |

## AMSGrad

[arXiv 1904.09237v1](https://arxiv.org/pdf/1904.09237v1#page=5), page 5, Algorithm 2

| Line | Equation |
| --- | --- |
| `g` | $g_t = \nabla f_t(x_t)$ |
| `m` | $m_{t} = \beta_{1t} m_{t-1} + (1 - \beta_{1t}) g_{t}$ |
| `v` | $v_{t} = \beta_2 v_{t-1} + (1 - \beta_2) g_{t}^2$ |
| `v_hat` | $\hat{v}_{t} = \max(\hat{v}_{t-1}, v_t)$ |
| `update` | $x_{t+1} = \Pi_{\mathcal{F},\sqrt{\hat{V}_t}}(x_{t} - \alpha_t m_{t}/ \sqrt{\hat{v}_t})$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **g²** | `v` |
| Is the moving average of the gradient corrected for its start at zero? | **no** | `update` |
| Is the second moving average corrected for its start at zero? | **no** | `v_hat` |
| Is the largest second average so far used, instead of the current one? | **yes** | `v_hat` |
| Is a small constant ε added to the square root in the update? | **no** | `update` |
| Is ε added inside the second moving average? | **no** | `v` |
| Does the update use a separate mix of m and the gradient, instead of m? | **no** | `update` |
| Does the update use only the sign of its direction? | **no** | `update` |
| Is there a weight decay term (λ times the parameters)? | **no** | `update` |
| Is the update scaled per layer by norms? | **no** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **no** | `update` |
| Are the parameters projected onto an allowed set? | **yes** | `update` |
| How is the step size written? | **can change per step** | `update` |
| Can the decay rate of m change from step to step? | **yes** | `m` |

## RAdam

[arXiv 1908.03265v4](https://arxiv.org/pdf/1908.03265v4#page=5), page 5, Algorithm 2

| Line | Equation |
| --- | --- |
| `g` | $g_t \gets \nabla_{\theta} f_t(\theta_{t - 1})$ |
| `v` | $v_t \gets \beta_2 v_{t - 1} + (1 - \beta_2) g_t^2$ |
| `m` | $m_t \gets \beta_1 m_{t - 1} + (1 - \beta_1) g_t$ |
| `m_hat` | $\widehat{m_t} \gets m_t / (1 - \beta_1^t)$ |
| `l` | $l_t \gets \sqrt{(1 - \beta_2^{t}) / v_t}$ |
| `r` | $r_t \gets \sqrt{\frac{(\rho_t - 4)(\rho_t - 2)\rho_\infty}{(\rho_\infty - 4)(\rho_\infty - 2)\rho_t}}$ |
| `update` | $\theta_t \gets \theta_{t-1} - \alpha_t r_t \widehat{m_t} l_t$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **g²** | `v` |
| Is the moving average of the gradient corrected for its start at zero? | **yes** | `m_hat` |
| Is the second moving average corrected for its start at zero? | **yes** | `l` |
| Is the largest second average so far used, instead of the current one? | **no** | `l` |
| Is a small constant ε added to the square root in the update? | **no** | `l` |
| Is ε added inside the second moving average? | **no** | `v` |
| Does the update use a separate mix of m and the gradient, instead of m? | **no** | `update` |
| Does the update use only the sign of its direction? | **no** | `update` |
| Is there a weight decay term (λ times the parameters)? | **no** | `update` |
| Is the update scaled per layer by norms? | **no** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **yes** | `r`, `update` |
| Are the parameters projected onto an allowed set? | **no** | `update` |
| How is the step size written? | **can change per step** | `update` |
| Can the decay rate of m change from step to step? | **no** | `m` |

## LAMB

[arXiv 1904.00962v5](https://arxiv.org/pdf/1904.00962v5#page=5), page 5, Algorithm 2

| Line | Equation |
| --- | --- |
| `g` | $g_t = \frac{1}{\vert \mathcal{S}_t\vert } \sum_{s_t \in \mathcal{S}_t}\nabla \ell(x_t, s_t)$ |
| `m` | $m_{t} = \beta_{1} m_{t-1} + (1 - \beta_{1}) g_{t}$ |
| `v` | $v_{t} = \beta_{2} v_{t-1} + (1 - \beta_{2}) g_{t}^2$ |
| `m_hat` | $m_t = m_t/(1 - {\beta}_1^t)$ |
| `v_hat` | $v_t = v_t/(1 - {\beta}_2^t)$ |
| `r` | $r_t = \frac{m_t}{\sqrt{v_t} + \epsilon}$ |
| `update` | $x_{t+1}^{(i)} = x_{t}^{(i)} - \eta_t \frac{\phi(\Vert x_t^{(i)}\Vert )}{\Vert r_t^{(i)} + \lambda x_t^{(i)}\Vert } (r_t^{(i)} + \lambda x_t^{(i)})$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **g²** | `v` |
| Is the moving average of the gradient corrected for its start at zero? | **yes** | `m_hat` |
| Is the second moving average corrected for its start at zero? | **yes** | `v_hat` |
| Is the largest second average so far used, instead of the current one? | **no** | `r` |
| Is a small constant ε added to the square root in the update? | **yes** | `r` |
| Is ε added inside the second moving average? | **no** | `v` |
| Does the update use a separate mix of m and the gradient, instead of m? | **no** | `r` |
| Does the update use only the sign of its direction? | **no** | `update` |
| Is there a weight decay term (λ times the parameters)? | **yes** | `update` |
| Is the update scaled per layer by norms? | **yes** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **no** | `update` |
| Are the parameters projected onto an allowed set? | **no** | `update` |
| How is the step size written? | **can change per step** | `update` |
| Can the decay rate of m change from step to step? | **no** | `m` |

## Lion

[arXiv 2302.06675v4](https://arxiv.org/pdf/2302.06675v4#page=24), page 24, Algorithm 2 (Lion Optimizer, ours)

| Line | Equation |
| --- | --- |
| `g` | $g_t \leftarrow \nabla_\theta f(\theta_{t-1})$ |
| `c` | $c_t \leftarrow \beta_1 m_{t-1} + (1-\beta_1)g_t$ |
| `update` | $\theta_t \leftarrow \theta_{t-1} - \eta_t(\text{sign}(c_t) + \lambda\theta_{t-1})$ |
| `m` | $m_t \leftarrow \beta_2 m_{t-1} + (1 - \beta_2)g_t$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **none** | `update` |
| Is the moving average of the gradient corrected for its start at zero? | **no** | `c` |
| Is the second moving average corrected for its start at zero? | **no** | `update` |
| Is the largest second average so far used, instead of the current one? | **no** | `update` |
| Is a small constant ε added to the square root in the update? | **no** | `update` |
| Is ε added inside the second moving average? | **no** | `update` |
| Does the update use a separate mix of m and the gradient, instead of m? | **yes** | `c`, `update` |
| Does the update use only the sign of its direction? | **yes** | `update` |
| Is there a weight decay term (λ times the parameters)? | **yes** | `update` |
| Is the update scaled per layer by norms? | **no** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **no** | `update` |
| Are the parameters projected onto an allowed set? | **no** | `update` |
| How is the step size written? | **can change per step** | `update` |
| Can the decay rate of m change from step to step? | **no** | `m` |

## AdaBelief

[arXiv 2010.07468v5](https://arxiv.org/pdf/2010.07468v5#page=2), page 2, Algorithm 2 (AdaBelief Optimizer)

| Line | Equation |
| --- | --- |
| `g` | $g_t \leftarrow \nabla_{\theta}f_t(\theta_{t-1})$ |
| `m` | $m_t \leftarrow \beta_1 m_{t-1} + (1 - \beta_1) g_t$ |
| `s` | $s_t \leftarrow \beta_2 s_{t-1}{+}(1 {-}\beta_2){\color{blue}(g_t {-} m_t)^2 {+}\epsilon}$ |
| `m_hat` | $\widehat{m_t} \leftarrow \frac{m_t} {1-\beta_1^t}$ |
| `s_hat` | $\widehat{s_t} \leftarrow \frac{s_t} {1-\beta_2^t}$ |
| `update` | $\theta_t \leftarrow \prod_{\mathcal{F},\sqrt{ \widehat{s_t}}} \Big( \theta_{t-1} - \frac{\alpha \widehat{m_t}} { \sqrt{{\color{blue} \widehat{s_t}}} + {\color{black} \epsilon} } \Big)$ |

| Question | Answer | Shown by |
| --- | --- | --- |
| What is the second moving average of? | **(g − m)²** | `s` |
| Is the moving average of the gradient corrected for its start at zero? | **yes** | `m_hat` |
| Is the second moving average corrected for its start at zero? | **yes** | `s_hat` |
| Is the largest second average so far used, instead of the current one? | **no** | `update` |
| Is a small constant ε added to the square root in the update? | **yes** | `update` |
| Is ε added inside the second moving average? | **yes** | `s` |
| Does the update use a separate mix of m and the gradient, instead of m? | **no** | `update` |
| Does the update use only the sign of its direction? | **no** | `update` |
| Is there a weight decay term (λ times the parameters)? | **no** | `update` |
| Is the update scaled per layer by norms? | **no** | `update` |
| Is there a factor that corrects the variance of the step size early in training? | **no** | `update` |
| Are the parameters projected onto an allowed set? | **yes** | `update` |
| How is the step size written? | **constant** | `update` |
| Can the decay rate of m change from step to step? | **no** | `m` |

## Symbols

A dash means that the paper's algorithm does not have it.

| Quantity | Adam | AdamW | AMSGrad | RAdam | LAMB | Lion | AdaBelief |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Parameters | $\theta$ | $\theta$ | $x$ | $\theta$ | $x$ | $\theta$ | $\theta$ |
| Gradient | $g$ | $g$ | $g$ | $g$ | $g$ | $g$ | $g$ |
| Learning rate | $\alpha$ | $\alpha$ | $\alpha$ | $\alpha$ | $\eta$ | $\eta$ | $\alpha$ |
| Moving average of the gradient | $m$ | $m$ | $m$ | $m$ | $m$ | $m$ | $m$ |
| Decay rate of that average | $\beta_1$ | $\beta_1$ | $\beta_1$ | $\beta_1$ | $\beta_1$ | $\beta_2$ | $\beta_1$ |
| Moving average of the squared gradient | $v$ | $v$ | $v$ | $v$ | $v$ | – | – |
| Decay rate of the second moving average | $\beta_2$ | $\beta_2$ | $\beta_2$ | $\beta_2$ | $\beta_2$ | – | $\beta_2$ |
| Weight decay | – | $\lambda$ | – | – | $\lambda$ | $\lambda$ | – |
| Small constant ε | $\epsilon$ | $\epsilon$ | – | – | $\epsilon$ | – | $\epsilon$ |

## The 21 pairs

What differs between the two papers. Everything else is the same.

### Adam and AdamW

- Is there a weight decay term (λ times the parameters)? no → yes
- How is the step size written? constant → constant times a schedule

### Adam and AMSGrad

- Is the moving average of the gradient corrected for its start at zero? yes → no
- Is the second moving average corrected for its start at zero? yes → no
- Is the largest second average so far used, instead of the current one? no → yes
- Is a small constant ε added to the square root in the update? yes → no
- Are the parameters projected onto an allowed set? no → yes
- How is the step size written? constant → can change per step
- Can the decay rate of m change from step to step? no → yes

### Adam and RAdam

- Is a small constant ε added to the square root in the update? yes → no
- Is there a factor that corrects the variance of the step size early in training? no → yes
- How is the step size written? constant → can change per step

### Adam and LAMB

- Is there a weight decay term (λ times the parameters)? no → yes
- Is the update scaled per layer by norms? no → yes
- How is the step size written? constant → can change per step

### Adam and Lion

- What is the second moving average of? g² → none
- Is the moving average of the gradient corrected for its start at zero? yes → no
- Is the second moving average corrected for its start at zero? yes → no
- Is a small constant ε added to the square root in the update? yes → no
- Does the update use a separate mix of m and the gradient, instead of m? no → yes
- Does the update use only the sign of its direction? no → yes
- Is there a weight decay term (λ times the parameters)? no → yes
- How is the step size written? constant → can change per step

### Adam and AdaBelief

- What is the second moving average of? g² → (g − m)²
- Is ε added inside the second moving average? no → yes
- Are the parameters projected onto an allowed set? no → yes

### AdamW and AMSGrad

- Is the moving average of the gradient corrected for its start at zero? yes → no
- Is the second moving average corrected for its start at zero? yes → no
- Is the largest second average so far used, instead of the current one? no → yes
- Is a small constant ε added to the square root in the update? yes → no
- Is there a weight decay term (λ times the parameters)? yes → no
- Are the parameters projected onto an allowed set? no → yes
- How is the step size written? constant times a schedule → can change per step
- Can the decay rate of m change from step to step? no → yes

### AdamW and RAdam

- Is a small constant ε added to the square root in the update? yes → no
- Is there a weight decay term (λ times the parameters)? yes → no
- Is there a factor that corrects the variance of the step size early in training? no → yes
- How is the step size written? constant times a schedule → can change per step

### AdamW and LAMB

- Is the update scaled per layer by norms? no → yes
- How is the step size written? constant times a schedule → can change per step

### AdamW and Lion

- What is the second moving average of? g² → none
- Is the moving average of the gradient corrected for its start at zero? yes → no
- Is the second moving average corrected for its start at zero? yes → no
- Is a small constant ε added to the square root in the update? yes → no
- Does the update use a separate mix of m and the gradient, instead of m? no → yes
- Does the update use only the sign of its direction? no → yes
- How is the step size written? constant times a schedule → can change per step

### AdamW and AdaBelief

- What is the second moving average of? g² → (g − m)²
- Is ε added inside the second moving average? no → yes
- Is there a weight decay term (λ times the parameters)? yes → no
- Are the parameters projected onto an allowed set? no → yes
- How is the step size written? constant times a schedule → constant

### AMSGrad and RAdam

- Is the moving average of the gradient corrected for its start at zero? no → yes
- Is the second moving average corrected for its start at zero? no → yes
- Is the largest second average so far used, instead of the current one? yes → no
- Is there a factor that corrects the variance of the step size early in training? no → yes
- Are the parameters projected onto an allowed set? yes → no
- Can the decay rate of m change from step to step? yes → no

### AMSGrad and LAMB

- Is the moving average of the gradient corrected for its start at zero? no → yes
- Is the second moving average corrected for its start at zero? no → yes
- Is the largest second average so far used, instead of the current one? yes → no
- Is a small constant ε added to the square root in the update? no → yes
- Is there a weight decay term (λ times the parameters)? no → yes
- Is the update scaled per layer by norms? no → yes
- Are the parameters projected onto an allowed set? yes → no
- Can the decay rate of m change from step to step? yes → no

### AMSGrad and Lion

- What is the second moving average of? g² → none
- Is the largest second average so far used, instead of the current one? yes → no
- Does the update use a separate mix of m and the gradient, instead of m? no → yes
- Does the update use only the sign of its direction? no → yes
- Is there a weight decay term (λ times the parameters)? no → yes
- Are the parameters projected onto an allowed set? yes → no
- Can the decay rate of m change from step to step? yes → no

### AMSGrad and AdaBelief

- What is the second moving average of? g² → (g − m)²
- Is the moving average of the gradient corrected for its start at zero? no → yes
- Is the second moving average corrected for its start at zero? no → yes
- Is the largest second average so far used, instead of the current one? yes → no
- Is a small constant ε added to the square root in the update? no → yes
- Is ε added inside the second moving average? no → yes
- How is the step size written? can change per step → constant
- Can the decay rate of m change from step to step? yes → no

### RAdam and LAMB

- Is a small constant ε added to the square root in the update? no → yes
- Is there a weight decay term (λ times the parameters)? no → yes
- Is the update scaled per layer by norms? no → yes
- Is there a factor that corrects the variance of the step size early in training? yes → no

### RAdam and Lion

- What is the second moving average of? g² → none
- Is the moving average of the gradient corrected for its start at zero? yes → no
- Is the second moving average corrected for its start at zero? yes → no
- Does the update use a separate mix of m and the gradient, instead of m? no → yes
- Does the update use only the sign of its direction? no → yes
- Is there a weight decay term (λ times the parameters)? no → yes
- Is there a factor that corrects the variance of the step size early in training? yes → no

### RAdam and AdaBelief

- What is the second moving average of? g² → (g − m)²
- Is a small constant ε added to the square root in the update? no → yes
- Is ε added inside the second moving average? no → yes
- Is there a factor that corrects the variance of the step size early in training? yes → no
- Are the parameters projected onto an allowed set? no → yes
- How is the step size written? can change per step → constant

### LAMB and Lion

- What is the second moving average of? g² → none
- Is the moving average of the gradient corrected for its start at zero? yes → no
- Is the second moving average corrected for its start at zero? yes → no
- Is a small constant ε added to the square root in the update? yes → no
- Does the update use a separate mix of m and the gradient, instead of m? no → yes
- Does the update use only the sign of its direction? no → yes
- Is the update scaled per layer by norms? yes → no

### LAMB and AdaBelief

- What is the second moving average of? g² → (g − m)²
- Is ε added inside the second moving average? no → yes
- Is there a weight decay term (λ times the parameters)? yes → no
- Is the update scaled per layer by norms? yes → no
- Are the parameters projected onto an allowed set? no → yes
- How is the step size written? can change per step → constant

### Lion and AdaBelief

- What is the second moving average of? none → (g − m)²
- Is the moving average of the gradient corrected for its start at zero? no → yes
- Is the second moving average corrected for its start at zero? no → yes
- Is a small constant ε added to the square root in the update? no → yes
- Is ε added inside the second moving average? no → yes
- Does the update use a separate mix of m and the gradient, instead of m? yes → no
- Does the update use only the sign of its direction? yes → no
- Is there a weight decay term (λ times the parameters)? yes → no
- Are the parameters projected onto an allowed set? no → yes
- How is the step size written? can change per step → constant
