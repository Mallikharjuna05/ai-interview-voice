(function () {
    const data = window.INTERVIEW_DATA;
    if (!data) return; // script loaded on a page without an active interview

    const questionPanel = document.getElementById('question-panel');
    const feedbackPanel = document.getElementById('feedback-panel');
    const questionText = document.getElementById('question-text');
    const answerBox = document.getElementById('answer-box');
    const submitBtn = document.getElementById('submit-btn');
    const skipBtn = document.getElementById('skip-btn');
    const nextBtn = document.getElementById('next-btn');
    const speakBtn = document.getElementById('speak-btn');
    const micBtn = document.getElementById('mic-btn');
    const micLabel = document.getElementById('mic-label');
    const waveformLive = document.getElementById('waveform-live');
    const unsupportedNote = document.getElementById('unsupported-note');
    const progressFill = document.querySelector('.progress-fill');
    const progressTag = document.querySelector('.progress-tag');

    let currentQuestionId = data.questionId;
    let recognizing = false;
    let recognition = null;

    // ---------- Text-to-Speech ----------
    function speakQuestion() {
        if (!('speechSynthesis' in window)) return;
        try {
            window.speechSynthesis.cancel();
            const utterance = new SpeechSynthesisUtterance(questionText.textContent);
            utterance.rate = 0.98;
            window.speechSynthesis.speak(utterance);
        } catch (e) {
            console.warn('TTS failed:', e);
        }
    }
    if (speakBtn) speakBtn.addEventListener('click', speakQuestion);

    // ---------- Speech-to-Text ----------
    const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognitionAPI) {
        if (micBtn) micBtn.disabled = true;
        if (unsupportedNote) unsupportedNote.classList.remove('hidden');
    } else {
        recognition = new SpeechRecognitionAPI();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = 'en-US';

        let baseText = '';

        recognition.onstart = () => {
            recognizing = true;
            baseText = answerBox.value ? answerBox.value.trim() + ' ' : '';
            micBtn.classList.add('recording');
            micLabel.textContent = 'Listening... tap to stop';
            waveformLive.classList.add('active');
        };

        recognition.onresult = (event) => {
            let interim = '';
            let final = '';
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    final += transcript + ' ';
                } else {
                    interim += transcript;
                }
            }
            if (final) baseText += final;
            answerBox.value = (baseText + interim).trim();
        };

        recognition.onerror = (event) => {
            console.warn('Speech recognition error:', event.error);
            stopRecognition();
            if (event.error === 'not-allowed' || event.error === 'permission-denied') {
                alert('Microphone access was denied. Please allow microphone access or type your answer instead.');
            }
        };

        recognition.onend = () => {
            stopRecognition();
        };

        function stopRecognition() {
            recognizing = false;
            micBtn.classList.remove('recording');
            micLabel.textContent = 'Tap to speak';
            waveformLive.classList.remove('active');
        }

        micBtn.addEventListener('click', () => {
            if (recognizing) {
                recognition.stop();
            } else {
                try {
                    recognition.start();
                } catch (e) {
                    console.warn('Could not start recognition:', e);
                }
            }
        });
    }

    // ---------- Submit / Next flow ----------
    async function submitAnswer() {
        const answer = answerBox.value.trim();
        submitBtn.disabled = true;
        submitBtn.textContent = 'Analyzing...';
        if (recognition && recognizing) recognition.stop();

        try {
            const res = await fetch(data.submitUrl, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    session_id: data.sessionId,
                    question_id: currentQuestionId,
                    answer: answer,
                }),
            });

            if (!res.ok) throw new Error('Request failed: ' + res.status);
            const result = await res.json();
            if (result.error) throw new Error(result.error);

            renderFeedback(result.feedback);
            questionPanel.classList.add('hidden');
            feedbackPanel.classList.remove('hidden');

            nextBtn.onclick = () => {
                if (result.done) {
                    window.location.href = '/interview/' + data.sessionId + '/report';
                } else {
                    loadNextQuestion(result.next_question);
                }
            };
        } catch (err) {
            console.error(err);
            alert('Something went wrong submitting your answer. Please try again.');
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Submit Answer';
        }
    }

    function renderFeedback(fb) {
        document.getElementById('score-circle').style.setProperty('--pct', fb.overall_score);
        document.getElementById('score-value').textContent = fb.overall_score;
        document.getElementById('verdict-text').textContent = fb.verdict;
        setBar('comm', fb.communication_score);
        setBar('conf', fb.confidence_score);
        setBar('tech', fb.technical_score);

        const tipsList = document.getElementById('tips-list');
        tipsList.innerHTML = '';
        (fb.tips || []).forEach(tip => {
            const li = document.createElement('li');
            li.textContent = tip;
            tipsList.appendChild(li);
        });
    }

    function setBar(name, val) {
        const bar = document.getElementById('bar-' + name);
        const label = document.getElementById('val-' + name);
        if (bar) bar.style.width = Math.min(val, 100) + '%';
        if (label) label.textContent = val + '/100';
    }

    function loadNextQuestion(nextQ) {
        currentQuestionId = nextQ.id;
        questionText.textContent = nextQ.question;
        answerBox.value = '';
        progressFill.style.width = Math.round((nextQ.number / nextQ.total) * 100) + '%';
        progressTag.textContent = 'Question ' + nextQ.number + ' of ' + nextQ.total;

        feedbackPanel.classList.add('hidden');
        questionPanel.classList.remove('hidden');
    }

    submitBtn.addEventListener('click', submitAnswer);
    skipBtn.addEventListener('click', () => {
        answerBox.value = '';
        submitAnswer();
    });
})();
