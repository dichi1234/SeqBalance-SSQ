# 双色球概率模型

输入截至给定日期的历史，估计下一期整组号码的概率，用按时间留出的开奖记录检验模型，再按通过检验的分布抽取候选号码。Python 3.10+，仅用标准库。

## 复现

在项目目录运行以下命令。真实数据快照 history.json 可从下方数据源下载。复现本次结果时请核对 forecast.json 中的 input_sha256，下方链接已固定到经过散列校验的提交。

~~~shell
python -m unittest -v
python ssq.py backtest --trace --output holdout.json
python ssq.py predict --cutoff 2026-11-17 --seed 42 --count 10
python ssq.py experiment --runs 200 --seed 42
~~~

predict 的 cutoff 表示最后允许使用的开奖日期。结果中的 cutoff 是实际用到的最后一期。用 --output 加一个新文件名可保存记录，已有文件会受到保护。若要开展前瞻检验，每次开奖前发布带版本和数据哈希的记录，开奖后用对应公告核对。

## 模型与检验

- 蓝球用平滑频率。每个号码从 10 个伪计数开始，加上该号码的历史计数，再除以总和。
- 红球用固定大小的集合分布。号码 i 的权重为历史计数加 160×6/33。一组六个号码的概率等于六项权重之积除以所有六元素子集的乘积和。用动态规划求归一化常数，也用它从同一分布精确抽样。权重本身不能直接解读为入选概率。
- 长期模型累计所有历史。近期模型让历史计数每 100 期减半，平滑项保持固定。红蓝两部分假设独立。
- 按期号排序，前 50% 热身，中间约 30% 比较两个模型的联合对数损失，后 20% 只评估胜出的候选。每期先打分再更新。损失为负自然对数概率，越低越好。
- 在留出集累计候选相对均匀分布的对数似然比。达到 ln(20) 才选用候选，否则使用均匀模型。在独立公平开奖和事先固定实验流程的假设下，似然比期望为 1，达到 20 的概率至多为 5%。反复更改截止点或试模型后挑选最好结果会改变这个解释。
- experiment 在每个偏差水平重新生成完整的历史，并重复选择和测试。仅调高蓝球 01 的相对权重 b，其出现概率为 b/(15+b)。detection_rate 表示通过上述门槛的比例。null_upper_tail_mc 是等长公平模拟中取得至少真实对数似然比的上尾比例（加一校正）。

## 项目结果

本地快照覆盖 2003001 至 2026132，共 3529 期。其中最后 706 期的联合对数似然比为 -0.571，低于 2.996 的启用门槛。本次选择均匀模型。forecast.json 保存 10 注可复现的候选。sensitivity.json 保存每档 200 次的模拟结果。模拟只检验单个蓝球持续偏高这一种偏差。

## 数据与许可

数据来自 [lottery-data 历史 JSON](https://raw.githubusercontent.com/yangxb919/lottery-data/cf7c139bd3046e65c101b62c71ee7b32b67dcccc/data/ssq.json)，记录标记的原始来源为 500.com。导入时检查号码范围、期内重复、日期顺序和年内期号连续性。数据快照仅供本地复现，代码采用 MIT 许可证。若从空白克隆运行，可以用以下命令下载数据。

~~~powershell
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/yangxb919/lottery-data/cf7c139bd3046e65c101b62c71ee7b32b67dcccc/data/ssq.json -OutFile history.json
~~~


![每档 200 次模拟的偏差识别率](sensitivity.png)

## v1.1 前瞻实验

从第 2026134 期起，v1.1 固定使用长期红球集合模型和均匀蓝球。这个假设来自已看过的历史留出集。新期每期同时冻结长期、近期、均匀及组合模型的分布，v1.0 按原算法选模型。两版本的主指标是每期 v11_gain_over_v10 的累计和，正值表示 v1.1 给实际结果分配了更高的联合似然。候选号码取自 v1.1。

首份本地记录是 forecast_2026134.json。输入在首版数据后补入了上海福彩公布的 2026133 期。预测用的 history_2026133.json 为本地快照。公开复算评分只需冻结文件及包含目标期开奖结果的同格式历史 JSON。

~~~shell
python prospective.py predict --data history_2026133.json --target 2026134
python prospective.py score --forecast forecast_2026134.json --data updated_history.json --output score_2026134.json
~~~

第二条命令在目标期收录后运行。评分读取预测文件内的权重与概率。输出包含两份输入的 SHA-256。每期在开奖前公开预测文件可建立独立时间记录，本地 generated_utc 字段仅记录生成时间。

## v1.2 模型比较

对照 [lottery-backtest 的策略源码](https://github.com/alf1ei/lottery-backtest/blob/main/src/lottery_backtest/strategies.py) 和 [Double 的模型说明](https://github.com/zigzag264/Double)，在本项目独立实现概率版本。热号使用最近 50 期计数加一，冷号取其倒数，遗漏使用距上次出现的期数加一。指数平滑沿用项目原有的 100 期半衰期。外部仓库直接选票或排名的成绩与这些概率版本有不同的评分口径。

运行 python benchmark.py 重现比较。前半段热身，中间段分别为红蓝球选择模型及指数（0.25、0.5、1，另含均匀），最后 706 期先预测再更新。指数越小，各号码之间的权重差越小。得分为实际开奖组合相对于均匀模型的累计自然对数似然增益。验证阶段选择红球长期权重开平方，蓝球近期权重取四次方根。该组合最终得分 +1.811，v1.1 为 +1.146。测试区间曾用于前两轮研究，视为探索性结果。完整逐策略与分项结果见 benchmark_results.json。

使用 python prospective.py predict --calibrated --target 2026134 --data history_2026133.json 可生成 v1.2 候选及各版本分布。独立保存的 forecast_2026134_v12.json 用于下一次评分，旧文件继续保留。

## 30 期前瞻验证

从 2026134 期起固定 v1.2 参数和随机种子 42，同时比较 v1.1、v1.0 和均匀基线。运行 python trial.py --data history.json 可查看累计对数得分并为已有预测核对 10 注命中情况。只有开奖前生成且存在对应开奖结果的记录才计分。若数据源延迟导致某期错过发预测的时间，复盘时须披露跳过的期号。目标为 30 份可评分预测。

仓库发布后，默认分支的 GitHub Actions 工作流每六小时查询一次历史源，把新增预测和评分提交到 trial 目录。Actions 需有仓库写权限。第 30 份预测评分后停止新增记录。开奖前是否公开应以 GitHub 推送或工作流记录时间核验。

## v1.3 固定大小行列式点过程（k-DPP）

红球核矩阵的对角线沿用 v1.2 权重 w。每个选中的互不相交号码对 (i,j) 的非对角元素为 sqrt(p*w_i*w_j)，其余为零。每个二阶块半正定，某注每包含一个完整号码对，组合权重乘以 (1-p)。按块做多项式卷积可精确归一化，从 v1.2 抽样并按上述因子接受可精确采样。蓝球沿用 v1.2。

回测根据历史共现计数相对近似期望的标准化残差，贪心选择最多四个不足共现的互斥对。在验证段和测试段开始时以及以热身结束为起点的每 50 期刷新号码对。仅用验证段选择 p，重新生成单期预测时用截止期前的全部数据刷新号码对。模型仅能描述这一类局部排斥。方法背景见 [Kulesza 与 Taskar 的 k-DPP 论文](https://icml.cc/2011/papers/611_icmlpaper.pdf)。

~~~shell
python kdpp.py --controls 12
python prospective.py predict --kdpp --data history_2026133.json --target 2026134
~~~

kdpp_results.json 保存真实历史和两类模拟的累计对数增益，基准为 v1.2。模拟中每种条件有 12 条等长历史，注入条件将四对指定号码的共现组合权重分别乘 0.25。2026134 期的独立实验预测见 forecast_2026134_v13.json。可用原 score 命令给该文件评分。
