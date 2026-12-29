package com.sh1roko.sdjupocket.data.model

/** 校园卡流水以账号和交易编号去重。 */
data class CardTx(
    val txId: String,
    val time: String,        // yyyy-MM-dd HH:mm
    val merchant: String,
    val amount: Double,      // 消费为正，充值为负
    val type: String,        // 消费 / 充值
)

/** A failed statement does not invalidate a successfully fetched balance. */
data class CardPayload(
    val balance: Double,
    val updatedAt: String,
    val transactions: List<CardTx>,
    val transactionsUpdated: Boolean = true,
)
