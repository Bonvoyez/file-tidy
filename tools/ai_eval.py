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
        "학교": ["통계학_중간고사_정리.pdf", "운영체제 3주차 강의자료.pptx", "선형대수 과제2.docx", "캡스톤 논문 초안.hwp",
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
        "학교": ["경제학원론 퀴즈 풀이.pdf", "세미나 발제문.hwp", "전공수업 팀과제 역할.docx", "오픈북 시험 정리.txt"],
        "업무": ["연간 사업계획서.pptx", "인수인계 문서.docx", "재고 현황표.xlsx", "고객 문의 대응 매뉴얼.pdf"],
        "금융": ["가계부 2026.xlsx", "대출 상환 스케줄.pdf", "국민연금 납부내역.pdf", "관리비 고지서.jpg"],
        "여행": ["다낭 패키지 안내.pdf", "공항 리무진 시간표.png", "캠핑장 예약 문자.jpg"],
        "건강": ["MRI 판독 소견서.pdf", "필라테스 수업 시간표.png", "알레르기 검사.pdf"],
        "취업": ["2차 면접 안내 메일.pdf", "직무적성검사 후기.txt", "연봉협상 메모.docx"],
        None: ["할 말.txt", "ppt 템플릿.pptx", "아이콘 모음.zip", "내 그림.png", "우리 가족.jpg", "레시피.docx", "비밀번호.txt", "참고.pdf"],
    },
}


# 실제 사용자의 다운로드 폴더에 있는 이름들을 본떠 만든 목록(이름은 지어냄). 질문을 고칠 때 이 목록을 봅니다.
REAL = {
    "ko": {
        "학교": ["2025 편입학전형 필답고사 수험생 유의사항.pdf", "2025년 교과과정표.hwp", "컴퓨터공학과 2026학년도 입학생 기준 교과과정.pdf",
               "입학년도 기준 이수구분별 학점 이수체계.pdf", "일반편입_컴퓨터공학과_홍길동_필수서류.pdf", "한국대학교 편입학원서.pdf",
               "홍길동-국문-성적증명서-202512.pdf", "홍길동-재학증명서.pdf", "교내 장학금 종류 및 지급기준.pdf",
               "네트워크 4계층 실습 TCP 연결 확인.pdf", "시스템 요구사항 정의서 실습 워크시트.docx", "홍길동_과제3.pdf",
               "AIoT 시스템 구조 및 센서 강의자료.pptx", "학점인정서 출력 학적부조회.pdf", "편입학생 학사안내자료(최종).hwp"],
        "교회": ["2026 대학부 동계수련회 은혜 되새김질.pdf", "교구 리더 면담카드(홍길동).hwp", "새가족 환영회 안내.pdf",
               "청년부 순모임 나눔 질문.docx", "주일예배 설교 요약.txt"],
        "취업": ["Resume_HongGilDong.pdf", "홍길동 이력서_2026.docx", "카카오 1차 면접 안내.pdf", "자기소개서 초안.hwp"],
        None: ["noname.pdf", "395705095noname.pdf", "20260212212015704.pdf", "noname (2).pdf"],
    },
}

# 질문을 다 고친 뒤에 확인하는 목록. 이 결과를 보고 질문을 고치지 않습니다. (REAL과 같은 종류, 다른 이름)
REAL_FRESH = {
    "ko": {
        "학교": ["2026 편입학 전형 합격자 등록 안내.pdf", "교과과정 안내서_2025학번.pdf", "학점 이수 현황표.xlsx",
               "편입학 지원서류 체크리스트.docx", "홍길동 재학증명서_발급본.pdf", "성적표_2학기.pdf", "교내 근로장학생 모집 공고.pdf",
               "소프트웨어공학 팀프로젝트 요구사항 명세서.docx", "데이터베이스 중간고사 범위.png", "운영체제 실습 제출본.pdf",
               "전공 선택과목 수강신청 안내.pdf"],
        "교회": ["청년부 수련회 일정표.pdf", "교구 순장 면담 기록.hwp", "새신자 양육 교재.pdf", "주일 설교 노트 0317.docx",
               "대학부 기도제목 나눔.txt"],
        "취업": ["삼성 SW직무적성검사 후기.txt", "Resume_Final_Kim.pdf", "채용 공고 정리.docx", "면접 합격 통보 메일.pdf"],
        None: ["noname (3).pdf", "새 문서 (3).docx", "스캔_20260102.pdf", "다운로드 (1).pdf"],
    },
}


# 내용을 읽을 수 있는 파일. 파일 이름이 아무 도움이 안 되는 이름이어도 내용으로 골라야 합니다. (이름, 내용, 정답)
CONTENT = [
    ("noname.pdf", "2026학년도 편입학 전형 모집요강. 지원자격, 원서접수 기간, 제출서류 목록, 전형별 반영 비율, 합격자 발표 일정", "학교"),
    ("문서.pdf", "수험생 유의사항. 시험 시간 입실 완료, 신분증과 수험표 지참, 휴대전화 전원 끄기, 부정행위 처리 기준", "학교"),
    ("자료.hwp", "2025학년도 입학생 기준 교과과정표. 전공필수 전공선택 이수학점 졸업 요건 1학년 1학기 2학기 개설 과목", "학교"),
    ("a1.pdf", "재학증명서. 위 사람은 본 대학 컴퓨터공학과에 재학 중임을 증명합니다. 학번 학년 학적 상태", "학교"),
    ("scan0021.pdf", "TCP 3-way handshake 실습. 패킷 캡처 결과, SYN, ACK 확인, 네트워크 계층별 분석 보고서 제출용", "학교"),
    ("noname (2).pdf", "대학부 수련회 말씀 요약. 하나님의 은혜, 기도제목, 조별 나눔 질문과 감사 제목", "교회"),
    ("면담.hwp", "교구 리더 면담카드. 이번 달 순모임 참석 현황, 새가족 심방 내용, 중보기도 제목", "교회"),
    ("문서(1).pdf", "주일 예배 순서. 찬양, 대표기도, 성경 봉독, 설교 말씀 요약, 헌금 및 광고", "교회"),
    ("resume.docx", "경력 사항, 프로젝트 경험, 보유 기술, 지원 직무, 자기소개와 입사 후 포부", "취업"),
    ("안내.pdf", "서류 전형 합격을 축하드립니다. 1차 면접 일정 및 장소 안내, 면접 시 지참 서류", "취업"),
    ("보고.docx", "3분기 영업 실적 보고. 매출 증감 원인 분석, 거래처별 현황, 다음 분기 계획 및 회의 안건", "업무"),
    ("내역.pdf", "11월 급여명세서. 기본급 상여금 국민연금 건강보험 소득세 공제 내역 실수령액", "금융"),
    ("일정.docx", "오사카 3박4일 일정. 항공편 출발 시간, 호텔 체크인, 오사카성 관람, 환전 및 준비물", "여행"),
    ("xx.pdf", "다음 주 마트 장보기 목록과 간단한 메모입니다", None),
    ("untitled.txt", "안녕하세요. 테스트입니다. 아무 내용 없음", None),
]


def run_content(server):
    right = picked = found = 0
    wrong = []
    for name, text, answer in CONTENT:
        got = server.choose(name, ai.DEFAULT_FOLDERS["ko"], "ko", text)
        picked += got is not None
        right += got is not None and got == answer
        found += answer is not None and got == answer
        if got != answer:
            wrong.append("%s: %s (정답 %s)" % (name, got, answer))
    expected = sum(1 for _, _, a in CONTENT if a)
    print("%-24s 내용 정확도 %3.0f%%  찾은 비율 %3.0f%%" % (ai.MODEL, 100 * right / max(picked, 1), 100 * found / expected))
    return wrong


# 영어 파일 이름. 질문을 고칠 때 이 목록을 봅니다. (이름은 모두 지어낸 것)
EN_REAL = {
    "en": {
        "School": ["Transfer Application Checklist.pdf", "2025 Course Catalog.pdf", "Eng102 Problem-Solution Proposal Draft.pdf",
                   "Homework_03.pdf", "Official Transcript.pdf", "CS Flowchart Assignment.pdf",
                   "Scholarship Eligibility Requirements.pdf", "Final Reflection Essay.docx"],
        "Church": ["Youth Group Retreat Schedule.pdf", "Sunday Sermon Notes.docx", "Small Group Prayer Requests.txt"],
        "Career": ["Resume_John_Kim.pdf", "Interview Invitation Email.pdf", "Cover Letter Draft.docx", "Job Offer Letter.pdf"],
        "Work": ["Q4 Budget Review.xlsx", "Team Standup Notes.docx"],
        "Finance": ["Credit Card Statement Nov.pdf", "Property Tax Receipt.pdf"],
        "Travel": ["Flight Itinerary Seoul.pdf", "Hotel Reservation Confirmation.pdf"],
        None: ["noname.pdf", "Untitled document (2).docx", "scan_0042.pdf", "IMG_4421.png"],
    },
}

# 영어 질문을 다 고친 뒤에 확인하는 목록. 이 결과를 보고 질문을 고치지 않습니다.
EN_FRESH = {
    "en": {
        "School": ["Transfer Admission Requirements 2026.pdf", "Degree Audit Report.pdf", "Syllabus - Data Structures.pdf",
                   "Midterm Study Guide.docx", "Lab 4 Writeup.pdf", "Enrollment Verification Letter.pdf",
                   "Course Registration Guide.pdf", "Calculus II Problem Set 5.pdf"],
        "Church": ["Worship Team Rehearsal Schedule.pdf", "Bible Study Notes Romans 8.docx", "Mission Trip Info Packet.pdf",
                   "Youth Group Small Group Questions.docx"],
        "Career": ["Software Engineer Resume v3.pdf", "Phone Screen Prep Notes.txt", "Offer Negotiation Notes.docx",
                   "LinkedIn Profile Draft.docx"],
        "Work": ["Quarterly Roadmap Review.pptx", "Client Meeting Agenda.docx", "Handover Document.docx"],
        "Finance": ["Rent Payment Receipt.pdf", "Bank Statement October.pdf", "W-2 2025.pdf"],
        "Travel": ["Boarding Pass Tokyo.pdf", "Airbnb Booking Confirmation.pdf"],
        "Health": ["Dental Insurance Claim.pdf", "Lab Results.pdf"],
        None: ["document.pdf", "New Text Document (4).txt", "scan_0007.pdf", "photo.png"],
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
        for cases in (CASES, FRESH, REAL, REAL_FRESH, EN_REAL, EN_FRESH):
            for line in run(server, cases):
                print("   ", line)
        for line in run_content(server):
            print("   ", line)
