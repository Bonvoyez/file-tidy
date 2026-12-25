"""AI 모델이 파일 이름을 얼마나 잘 나누는지 잽니다. 실행: python3 tools/ai_eval.py (llm/ 실행기와 내려받은 모델이 필요합니다)

정확도: AI가 폴더를 고른 것 중 맞은 비율 (틀리게 옮기는 것이 가장 나쁩니다)
찾은 비율: 폴더가 있어야 하는 파일 중 맞게 고른 비율
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ai  # noqa: E402
import titles  # noqa: E402
from rules import EXTENSION_RULES  # noqa: E402

# 앱은 음악·동영상·설치파일과 뜻 없는 이름을 AI에게 묻지 않습니다. 같은 조건으로 잽니다.
SKIPPED = {"." + e for f in ("음악", "동영상", "설치파일") for e in EXTENSION_RULES[f].split()}

CASES = {
    "ko": {
        "학업": ["통계학_중간고사_정리.pdf", "운영체제 3주차 강의자료.pptx", "선형대수 과제2.docx", "캡스톤 논문 초안.hwp",
               "자료구조 기말 족보.pdf", "데이터베이스 실습 보고서.docx", "영어회화 수업 필기.txt", "머신러닝 lecture05.pdf"],
        "업무": ["3분기 매출 보고.xlsx", "주간 회의록_0312.docx", "신제품 기획안.pptx", "거래처 제안서_최종.pdf",
               "팀 업무분장표.xlsx", "프로젝트 일정 관리.xlsx"],
        "금융": ["2026 연말정산 간소화.pdf", "급여명세서_11월.pdf", "신한카드 이용내역.xlsx", "자동차 보험증권.pdf",
               "전기요금 영수증.jpg", "원천징수영수증.pdf"],
        "여행": ["오사카 항공권 e티켓.pdf", "제주도 3박4일 일정.docx", "호텔 예약 확인서.pdf", "여권 사본.jpg", "유럽여행 준비물.txt"],
        "건강": ["건강검진 결과표.pdf", "처방전_내과.jpg", "헬스 운동 루틴.xlsx", "치과 진료비 내역.pdf"],
        "취업": ["자기소개서_네이버.docx", "이력서_2026.pdf", "면접 예상 질문.txt", "포트폴리오_허.pdf", "카카오 채용공고.pdf"],
        None: ["asdfgh.pdf", "새 파일.txt", "aaa111.zip", "final_v2.pdf", "IMG_4821.jpg", "고양이.png", "노래 모음.mp3",
               "ㅁㄴㅇㄹ.docx", "gemini_generated_image_x8k2.png", "KakaoTalk_20261102.jpg"],
    },
    "en": {
        "School": ["Calculus Midterm Review.pdf", "CS101 Lecture 4.pptx", "history essay draft.docx", "physics lab report.pdf"],
        "Work": ["Q3 sales report.xlsx", "meeting minutes March.docx", "client proposal.pdf", "project roadmap.pptx"],
        "Finance": ["2025 tax return.pdf", "bank statement April.pdf", "electricity bill.pdf", "payslip_oct.pdf"],
        "Travel": ["flight boarding pass.pdf", "Tokyo itinerary.docx", "hotel booking confirmation.pdf"],
        "Health": ["blood test results.pdf", "prescription.jpg", "workout plan.xlsx"],
        "Career": ["resume_2026.pdf", "cover letter Google.docx", "interview questions.txt"],
        None: ["asdf.pdf", "untitled.txt", "IMG_2201.jpg", "cat.png", "x7f9q.zip", "final final.docx"],
    },
}


# 질문 방식을 다 정한 뒤에 만든 목록. 이 결과를 보고 질문을 고치지 않습니다.
FRESH = {
    "ko": {
        "학업": ["경제학원론 퀴즈 풀이.pdf", "세미나 발제문.hwp", "전공수업 팀과제 역할.docx", "오픈북 시험 정리.txt"],
        "업무": ["연간 사업계획서.pptx", "인수인계 문서.docx", "재고 현황표.xlsx", "고객 문의 대응 매뉴얼.pdf"],
        "금융": ["가계부 2026.xlsx", "대출 상환 스케줄.pdf", "국민연금 납부내역.pdf", "관리비 고지서.jpg"],
        "여행": ["다낭 패키지 안내.pdf", "공항 리무진 시간표.png", "캠핑장 예약 문자.jpg"],
        "건강": ["MRI 판독 소견서.pdf", "필라테스 수업 시간표.png", "알레르기 검사.pdf"],
        "취업": ["2차 면접 안내 메일.pdf", "직무적성검사 후기.txt", "연봉협상 메모.docx"],
        None: ["할 말.txt", "ppt 템플릿.pptx", "아이콘 모음.zip", "내 그림.png", "우리 가족.jpg", "레시피.docx", "비밀번호.txt", "참고.pdf"],
    },
}


def run(server, cases=CASES):
    total = picked = right = expected = found = 0
    wrong = []
    start = time.time()
    for lang, groups in cases.items():
        for answer, names in groups.items():
            for name in names:
                stem, ext = Path(name).stem, Path(name).suffix.lower()
                skip = ext in SKIPPED or titles.is_meaningless(stem)
                got = None if skip else server.choose(name, ai.DEFAULT_FOLDERS[lang], lang)
                total += 1
                expected += answer is not None
                picked += got is not None
                right += got is not None and got == answer
                found += answer is not None and got == answer
                if got != answer:
                    wrong.append("%s: %s (정답 %s)" % (name, got, answer))
    print("%-24s 정확도 %3.0f%%  찾은 비율 %3.0f%%  파일당 %.2f초" % (
        ai.MODEL, 100 * right / max(picked, 1), 100 * found / expected, (time.time() - start) / total))
    return wrong


if __name__ == "__main__":
    if not ai.has_model():
        ai.download(lambda percent: None)
    with ai.Server() as server:
        for cases in (CASES, FRESH):
            for line in run(server, cases):
                print("   ", line)
