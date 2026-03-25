# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path


SummaryRecord = dict[str, str | int]
"""
婕忔礊绫诲瀷姹囨€昏褰曠被鍨嬪埆鍚?

姣忎釜璁板綍鍖呭惈缂洪櫡ID銆佷弗閲嶇▼搴︺€佹秷鎭弿杩般€佸嚭鐜版鏁板拰CWE缂栧彿绛変俊鎭?
"""


def summarize_cppcheck_xml(xml_path: str | Path) -> dict[str, SummaryRecord]:
    """
    瑙ｆ瀽骞舵眹鎬籆ppcheck XML鍒嗘瀽缁撴灉
    
    浠嶤ppcheck鐢熸垚鐨刋ML鏂囦欢涓彁鍙栨墍鏈夐敊璇俊鎭紝鎸夌己闄稩D杩涜鍒嗙粍缁熻锛?
    骞舵寜鍑虹幇娆℃暟闄嶅簭鎺掑垪锛屼负鍚庣画鐨勬櫤鑳藉垎鏋愭彁渚涚粨鏋勫寲杈撳叆鏁版嵁銆?
    
    XML缁撴瀯璇存槑锛?
    Cppcheck鐢熸垚鐨刋ML鏂囦欢鍖呭惈澶氫釜<error>鍏冪礌锛屾瘡涓厓绱犱唬琛ㄤ竴涓娴嬪埌鐨勯棶棰樸€?
    姣忎釜<error>鍏冪礌鍖呭惈浠ヤ笅閲嶈灞炴€э細
    - id: 缂洪櫡绫诲瀷鏍囪瘑绗︼紙濡?bufferAccessOutOfBounds"锛?
    - severity: 涓ラ噸绋嬪害锛坋rror/warning/style/performance绛夛級
    - msg: 绠€鐭敊璇秷鎭?
    - verbose: 璇︾粏閿欒娑堟伅锛堝寘鍚叿浣撻棶棰樻弿杩帮級
    - cwe: CWE缂栧彿锛堝鏋滈€傜敤锛?
    
    澶勭悊閫昏緫锛?
    1. 瑙ｆ瀽XML鏂囦欢锛屾煡鎵炬墍鏈?error>鍏冪礌
    2. 鎻愬彇姣忎釜閿欒鐨勫叧閿俊鎭紙ID銆佹秷鎭€佷弗閲嶇▼搴︺€丆WE绛夛級
    3. 鎸夌己闄稩D鍒嗙粍锛岀粺璁℃瘡涓己闄风被鍨嬬殑鍑虹幇娆℃暟
    4. 鍚堝苟鍚屼竴缂洪櫡绫诲瀷鐨勪俊鎭紝淇濈暀闈炵┖鍊?
    5. 鎸夊嚭鐜版鏁伴檷搴忋€佺己闄稩D鍗囧簭杩涜鎺掑簭
    6. 杩斿洖鏈夊簭鐨勬眹鎬诲瓧鍏?
    
    鍙傛暟:
        xml_path: XML鏂囦欢璺緞锛堝瓧绗︿覆鎴朠ath瀵硅薄锛?
        
    杩斿洖鍊?
        dict[str, SummaryRecord]: 鎸夌己闄稩D鍒嗙粍鐨勬眹鎬诲瓧鍏革紝宸叉寜鍑虹幇娆℃暟鎺掑簭
        瀛楀吀缁撴瀯绀轰緥锛?
        {
            "bufferAccessOutOfBounds": {
                "Defect ID": "bufferAccessOutOfBounds",
                "Severity": "error",
                "Message": "Array 'arr[10]' accessed at index 15, which is out of bounds.",
                "num_occur": 5,
                "cwe": "125"
            },
            ...
        }
        
    寮傚父澶勭悊:
        - FileNotFoundError: XML鏂囦欢涓嶅瓨鍦?
        - ET.ParseError: XML鏍煎紡閿欒
        - 鍏朵粬IO寮傚父锛氭枃浠惰鍙栧け璐?
        
    浣跨敤鍦烘櫙:
        - 涓烘櫤鑳藉垎鏋愭ā鍧楁彁渚涚粨鏋勫寲杈撳叆
        - 鐢熸垚婕忔礊棰戞缁熻鎶ュ憡
        - 鏀寔澶氬伐鍏风粨鏋滃姣斿垎鏋?
    """
    tree = ET.parse(Path(xml_path))
    summary_by_id: dict[str, SummaryRecord] = {}

    for error in tree.findall(".//error"):
        defect_id = (error.attrib.get("id") or "").strip()
        if not defect_id:
            continue

        verbose_message = (error.attrib.get("verbose") or "").strip()
        fallback_message = (error.attrib.get("msg") or "").strip()
        message = verbose_message or fallback_message
        severity = (error.attrib.get("severity") or "").strip()
        cwe = (error.attrib.get("cwe") or "").strip()

        record = summary_by_id.get(defect_id)
        if record is None:
            summary_by_id[defect_id] = {
                "Defect ID": defect_id,
                "Severity": severity,
                "Message": message,
                "num_occur": 1,
                "cwe": cwe,
            }
            continue

        record["num_occur"] = int(record["num_occur"]) + 1
        if not str(record["Severity"]):
            record["Severity"] = severity
        if not str(record["Message"]):
            record["Message"] = message
        if not str(record["cwe"]):
            record["cwe"] = cwe

    sorted_items = sorted(
        summary_by_id.items(),
        key=lambda item: (-int(item[1]["num_occur"]), item[0]),
    )
    return dict(sorted_items)


def main() -> None:
    """
    鍛戒护琛屼富鍑芥暟
    
    鎻愪緵鍛戒护琛屾帴鍙ｆ潵瑙ｆ瀽Cppcheck XML鏂囦欢骞惰緭鍑篔SON鏍煎紡鐨勬眹鎬荤粨鏋溿€?
    璇ュ嚱鏁版敮鎸佺嫭绔嬭繍琛岋紝涔熷彲浣滀负妯″潡琚叾浠朠ython鑴氭湰璋冪敤銆?
    
    浣跨敤鏂规硶:
        python xml_error_summary.py <xml_file_path>
        
    鍛戒护琛屽弬鏁?
        xml_path: 蹇呴渶鍙傛暟锛屽緟鍒嗘瀽鐨刋ML鏂囦欢璺緞
        
    杈撳嚭:
        鏍煎紡鍖栫殑JSON瀛楃涓诧紝鍖呭惈鎸夊嚭鐜版鏁版帓搴忕殑缂洪櫡姹囨€讳俊鎭?
        杈撳嚭鍒版爣鍑嗚緭鍑?stdout)锛屼究浜庣閬撴搷浣滃拰閲嶅畾鍚?
        
    閿欒澶勭悊:
        - 鍙傛暟缂哄け锛氭樉绀哄府鍔╀俊鎭?
        - 鏂囦欢涓嶅瓨鍦細鎶涘嚭FileNotFoundError
        - XML瑙ｆ瀽閿欒锛氭姏鍑篍T.ParseError
        - 鍏朵粬寮傚父锛氭樉绀洪敊璇俊鎭苟閫€鍑?
        
    搴旂敤鍦烘櫙:
        1. 鑴氭湰鑷姩鍖栵細鍦–I/CD娴佺▼涓敓鎴愬垎鏋愭姤鍛?
        2. 璋冭瘯宸ュ叿锛氬揩閫熸煡鐪媂ML鍒嗘瀽缁撴灉鐨勬眹鎬讳俊鎭?
        3. 鏁版嵁棰勫鐞嗭細涓哄叾浠栧垎鏋愬伐鍏锋彁渚涚粨鏋勫寲杈撳叆
    """
    parser = argparse.ArgumentParser(description="姹囨€?cppcheck XML 涓殑 error 淇℃伅")
    parser.add_argument("xml_path", help="寰呭垎鏋愮殑 XML 鏂囦欢璺緞")
    args = parser.parse_args()

    summary = summarize_cppcheck_xml(args.xml_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
