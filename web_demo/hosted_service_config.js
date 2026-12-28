/*
 * 这是公开服务地址，不是密钥。
 * 托管服务部署在同一台 ECS 的 /opt/MEOMEO；对外复用主项目 HTTPS 域名下的
 * /meomeo/ 路径。服务端验收通过后，才把 api_base_url 改成
 * https://www.ai-yundian.com/meomeo。
 * 任何 API Key、短信凭证、支付宝私钥都不能写进这个文件。
 */
window.MEOMEO_HOSTED_CONFIG = Object.freeze({
    api_base_url: "https://www.ai-yundian.com/meomeo"
});
