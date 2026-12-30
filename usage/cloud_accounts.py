"""云账户查询。仅用各平台官方 SDK 构造只读请求，网络层统一拒绝跳转。"""

from urllib.parse import urlencode

from . import cn_quota, quotas

HOSTS = {
    "aliyun": "business.aliyuncs.com",
    "tencent": "billing.tencentcloudapi.com",
    "tokenhub": "tokenhub.tencentcloudapi.com",
    "volcengine": "billing.volcengineapi.com",
    "baidu": "billing.baidubce.com",
}


def fetch(kind, access, secret, product="personal"):
    host = HOSTS[kind]
    url = "https://" + host + "/"
    if kind == "baidu":
        return cn_quota.baidu_balance(access, secret)
    if kind == "aliyun":
        from aliyunsdkcore.auth.composer.rpc_signature_composer import get_signed_url

        # RPC 公共参数放进表单，避免 AccessKeyId 和签名进入 URL。
        params = {
            "Action": "QueryAccountBalance",
            "Version": "2017-12-14",
            "RegionId": "cn-hangzhou",
        }
        path, _ = get_signed_url(params, access, secret, "JSON", "POST", {})
        return quotas.request_json(
            url,
            {"Content-Type": "application/x-www-form-urlencoded"},
            path.split("?", 1)[1].encode("ascii"),
        )
    if kind == "volcengine":
        from volcengine.auth.SignerV4 import SignerV4
        from volcengine.base.Request import Request
        from volcengine.Credentials import Credentials

        req = Request()
        req.host = host
        req.headers["Host"] = host
        req.method = "GET"
        req.path = "/"
        req.query = {"Action": "QueryBalanceAcct", "Version": "2022-01-01"}
        SignerV4.sign(req, Credentials(access, secret, "billing", "cn-beijing"))
        return quotas.request_json(url + "?" + urlencode(req.query), dict(req.headers))

    from tencentcloud.common.common_client import CommonClient
    from tencentcloud.common.credential import Credential
    from tencentcloud.common.http.request import RequestInternal

    if kind == "tokenhub":
        if product not in ("personal", "personal-hunyuan"):
            raise ValueError("未知套餐")
        version, action, args = (
            "2026-03-22",
            "DescribeTokenPlanPersonalPackage",
            {"ProductType": product},
        )
    else:
        version, action, args = "2018-07-09", "DescribeAccountBalance", {}
    client = CommonClient(
        host.split(".")[0], version, Credential(access, secret), "ap-guangzhou"
    )
    # 固定 SDK 版本。只构造 TC3 请求，保持签名时的原始 JSON 字节和 Host。
    client.profile.httpProfile.endpoint = host
    req = RequestInternal(host, "POST", "/")
    client._build_req_with_tc3_signature(action, args, req)
    if req.header["Host"] != host:
        raise ValueError("端点不匹配")
    return quotas.request_json(url, req.header, req.data.encode("utf-8"))
