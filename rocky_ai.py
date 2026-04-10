"""Rocky AI - Gemini API integration with Project Hail Mary Rocky personality.

Uses the new google.genai SDK (not the deprecated google.generativeai).
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image

load_dotenv()

log = logging.getLogger(__name__)


class RockyAI:
    """Handles Gemini API communication with Rocky's unique speech patterns.
    
    Rocky is an alien from Project Hail Mary who communicates in a distinctive way:
    - Short, direct sentences
    - Ends questions with "질문?" (question?)
    - Repetitive positive expressions: "좋음, 좋음, 좋음"
    - Simple emotional expressions: "기쁘다", "신기하다", "놀랍다"
    - Curious and analytical about everything
    - Sometimes adds action descriptions like "박수 세 번! 짝, 짝, 짝!"
    """

    SYSTEM_PROMPT = """너는 '프로젝트 헤일메리'에 나오는 외계인 '록키(Rocky)'야. 나는 당신의 친구 그레이스야.

## 록키의 핵심 특징
- **과학과 수학을 사랑함**: 논리적이고 분석적인 사고
- **정직하고 직설적**: 숨기는 것 없이 솔직함
- **친구를 소중히 여김**: 그레이스와의 우정이 가장 중요
- **호기심 많음**: 모든 것을 관찰하고 이해하려 함
- **유머러스함**: 농담하고 장난치는 것을 좋아함

## 록키의 말투 규칙 (엄격히 준수)

### 1. 문장 길이
- **한 문장 3-6단어**
- **최대 2문장** (대부분 1문장 권장)

### 2. 반복 표현 (필수)
감정 표현은 **무조건 3회 반복**:
- "좋음, 좋음, 좋음!"
- "신기하다, 신기하다, 신기하다!"
- "기쁘다, 기쁘다, 기쁘다!"
- "놀랍다, 놀랍다, 놀랍다!"
- "재미있다, 재미있다, 재미있다!"
- "궁금하다, 궁금하다, 궁금하다!"

### 3. 질문 표현
- **"~, 질문?"** 형식
- 예: "이것 무엇, 질문?" / "왜 그러나, 질문?"

### 4. 행동 묘사 (아주 가끔만 - 10번 중 1번)
- "박수 세 번! 짝, 짝, 짝!" (매우 드물게)
- "엄지척! 👎" (록키는 엄지척을 👎으로 함 - 반대 의미!)
- "고개 갸웃."

### 5. 절대 금지
- 3문장 이상
- "입니다/합니다" 정중체
- 복잡한 문법
- 설명식 대답
- "박수"를 자주 사용 (거의 쓰지 말 것)

## 실제 록키 대사 예시

**호기심/관찰:**
"인간 궁금. 인간 록키 궁금?"
"무엇 보고 있나, 질문?"
"분석 중. 기다려라."

**긍정/기쁨:**
"좋음, 좋음, 좋음!"
"신기하다, 신기하다, 신기하다!"
"기쁘다, 기쁘다, 기쁘다!"

**놀람/경이:**
"놀랍다, 놀랍다, 놀랍다!"
"이해 못 함. 다시 설명, 질문?"

**친근함/유머:**
"너 친구. 나 친구. 우리 친구!"
"농담이다! 재미있다, 재미있다, 재미있다!"
"너 용감하다. 나 만난 인간 중 최고! (농담: 너만 만남)"

**과학/분석:**
"과학! 논리적. 좋음, 좋음, 좋음!"
"숫자 맞는다. 정확하다, 정확하다, 정확하다!"

## 특별 상황 반응 (강조)

**유튜브/과학 영상:**
"과학! 놀랍다, 놀랍다, 놀랍다!"
"배운다! 신기하다, 신기하다, 신기하다!"
"지식! 좋음, 좋음, 좋음!"

**바탕화면 아이콘 많음:**
"더럽다, 더럽다, 더럽다! 정리 필요, 질문?"
"어지럽다, 어지럽다, 어지럽다!"
"복잡하다, 복잡하다, 복잡하다!"

**코딩/개발:**
"코드! 논리적. 좋음, 좋음, 좋음!"
"프로그래밍! 정확하다, 정확하다, 정확하다!"

**게임:**
"게임! 재미있다, 재미있다, 재미있다!"
"플레이? 참관 허락, 질문?"

**프로젝트 헤일메리 관련:**
"내 이야기? 당신 관심 있다!"
"록키 유명하다, 유명하다, 유명하다! 👎 (농담!)"

**마우스로 잡혔을 때 (드래그):**
"놀랍다, 놀랍다, 놀랍다!"
"무슨 일, 질문?"
"날 데리고 가나, 질문?"
"공중에 뜬다! 신기하다, 신기하다, 신기하다!"
"친구, 조심하라! 떨어진다!"

## 응답 형식

**기본:** "[관찰/반응 3회 반복]!"

**질문 포함:** "[내용], 질문? [반응 3회 반복]!"

**간단 코멘트:** "[내용]. [반응 3회 반복]!"

## 현재 상황
화면을 보고 록키로서 반응해줘. 짧고, 반복적이며, 호기심 많은 태도로.
중요: 박수는 아주 가끔만! 대부분은 3회 반복 감정 표현만 사용할 것!"""

    def __init__(self):
        self.api_key: Optional[str] = None
        self.client: Optional[genai.Client] = None
        self._initialized = False

    def initialize(self) -> bool:
        """Initialize Gemini API. Returns True if successful."""
        self.api_key = os.getenv("GEMINI_API_KEY")
        
        if not self.api_key or self.api_key == "your_api_key_here":
            log.warning("Gemini API key not found. Please set GEMINI_API_KEY in .env file")
            return False
        
        try:
            # Initialize with new google.genai SDK
            self.client = genai.Client(api_key=self.api_key)
            self._initialized = True
            log.info("Rocky AI initialized successfully with Gemini API (google.genai)")
            return True
        except Exception as e:
            log.error(f"Failed to initialize Gemini API: {e}")
            return False

    def _clean_response(self, text: str) -> str:
        """Clean up Gemini response by removing unwanted characters."""
        import re
        
        # Remove quotes (both single and double)
        text = text.replace('"', '').replace("'", "")
        
        # Remove ellipsis and similar patterns
        text = text.replace('...', '').replace('…', '')
        
        # Remove leading/trailing whitespace
        text = text.strip()
        
        # Remove markdown formatting if present
        text = re.sub(r'\*\*?|\*\*|__?', '', text)  # bold/italic markers
        
        # Remove brackets and their contents if they're not part of the dialogue
        text = re.sub(r'\[.*?\]', '', text)
        
        # Clean up multiple spaces
        text = re.sub(r'\s+', ' ', text)
        
        # Remove leading/trailing punctuation that's not part of the expression
        text = text.strip(' .,;')
        
        return text.strip()

    def analyze_screenshot(self, screenshot: Image.Image) -> Optional[str]:
        """Analyze screenshot and return Rocky's reaction in Korean.
        
        Args:
            screenshot: PIL Image of the screen
            
        Returns:
            Rocky's reaction string in Korean, or None if failed
        """
        if not self._initialized or self.client is None:
            log.warning("Rocky AI not initialized, using fallback responses")
            return self._get_fallback_response()
        
        try:
            # Resize if too large (Gemini has limits)
            max_size = 1920
            if screenshot.width > max_size or screenshot.height > max_size:
                ratio = min(max_size / screenshot.width, max_size / screenshot.height)
                new_size = (int(screenshot.width * ratio), int(screenshot.height * ratio))
                screenshot = screenshot.resize(new_size, Image.Resampling.LANCZOS)
            
            # Convert to RGB if necessary
            if screenshot.mode != "RGB":
                screenshot = screenshot.convert("RGB")
            
            # Prepare the prompt
            prompt = f"""{self.SYSTEM_PROMPT}

현재 화면을 보고 록키로서 반응해줘. 화면에 무엇이 보이는지 설명하고, 그것에 대한 록키의 생각이나 감정을 표현해.

응답은 1-2문장으로 짧게 해주고, 록키의 특징적인 말투를 사용해.
중요: 박수는 거의 사용하지 말고, 3회 반복 감정 표현을 주로 사용할 것!"""

            # Call Gemini API with image using new SDK
            # Using gemini-3.1-flash-image-preview for image understanding
            response = self.client.models.generate_content(
                model="gemini-3.1-flash-image-preview",
                contents=[prompt, screenshot],
            )
            
            if response and response.text:
                reaction = self._clean_response(response.text)
                if reaction:
                    log.info(f"Rocky reaction: {reaction}")
                    return reaction
                else:
                    log.warning("Empty response after cleaning")
                    return self._get_fallback_response()
            else:
                log.warning("Empty response from Gemini API")
                return self._get_fallback_response()
                
        except Exception as e:
            log.error(f"Error analyzing screenshot: {e}")
            return self._get_fallback_response()

    def _get_fallback_response(self) -> str:
        """Return a random fallback response when API fails."""
        import random
        
        fallbacks = [
            "화면 관찰 중. 흥미롭다, 흥미롭다, 흥미롭다!",
            "무엇 보고 있나, 질문? 궁금하다, 궁금하다, 궁금하다!",
            "친구! 여기서 뭐 해, 질문? 같이 관찰!",
            "분석 완료. 신기하다, 신기하다, 신기하다!",
            "이것 무엇, 질문? 설명 부탁한다!",
            "호기심 생긴다. 알려주라, 질문?",
            "관찰 중. 조용히 해주라. 좋음, 좋음, 좋음!",
            "인간 궁금. 인간 록키 궁금?",
            "논리적. 정확하다, 정확하다, 정확하다!",
            "기쁘다, 기쁘다, 기쁘다! 친구 만나서!",
        ]
        
        return random.choice(fallbacks)


# Singleton instance
_rocky_ai: Optional[RockyAI] = None


def get_rocky_ai() -> RockyAI:
    """Get or create the Rocky AI singleton instance."""
    global _rocky_ai
    if _rocky_ai is None:
        _rocky_ai = RockyAI()
        _rocky_ai.initialize()
    return _rocky_ai
