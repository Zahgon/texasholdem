# pylint: disable=too-many-lines
"""
The game module includes lightweight data classes:

    - :class:`Player`
    - :class:`Pot`
    - :class:`GameState`

It also includes the main :class:`TexasHoldEm` class.

"""
from __future__ import annotations

import os
from typing import Iterator, Callable, Dict, Tuple, Optional, Union, List, Iterable
from collections import deque
from enum import Enum, auto
import random
import warnings

from deprecated.sphinx import versionadded, versionchanged

from texasholdem.card.card import Card
from texasholdem.card.deck import Deck
from texasholdem.game.history import (
    History,
    PrehandHistory,
    BettingRoundHistory,
    PlayerAction,
    HistoryImportError,
    SettleHistory,
)
from texasholdem.game.action_type import ActionType
from texasholdem.game.hand_phase import HandPhase
from texasholdem.game.player_state import PlayerState
from texasholdem.game.move import MoveIterator
from texasholdem.evaluator import evaluator
from texasholdem.util.functions import check_raise


class Player:
    # pylint: disable=too-few-public-methods
    """
    The :class:`TexasHoldEm` class uses this
    class as a bookkeeping mechanism.

    Attributes:
        player_id (int): The player id
        chips (int): The number of chips the player has behind them
        state (PlayerState): The player state
        last_pot (int): The pot id of the last pot the player is eligible for.

    """

    def __init__(self, player_id, chips):
        self.player_id = player_id
        self.chips = chips
        self.state = PlayerState.IN

        # invariant: last_pot is the newest pot that player is eligible for
        self.last_pot = 0


class Pot:
    """
    Class representing a betting pot, players will post to the pot.
    If players post more than the raised amount, we set the new raised amount.

    At the end of a betting round, the bets are consolidated and reset.

    Attributes:
        amount (int): The amount of chips in the pot NOT including the current betting round
        raised (int): The highest bet amount in the current betting round
        player_amounts (Dict[int, int]): A map from player id to # chips each player has posted
                                         this round

    """

    def __init__(self):
        self.amount = 0
        self.raised = 0
        self.player_amounts = {}

    def chips_to_call(self, player_id: int) -> int:
        """Returns the amount of chips to call for the given player.

        Args:
            player_id (int): The player_id of the player in the pot

        Returns:
            int: The amount the player needs to call to be in this pot.
              This is just :attr:`raised` if the player hasn't bet yet.

        """
        return self.raised - self.player_amounts.get(player_id, 0)

    def player_post(self, player_id: int, amount: int):
        """
        The given player posts amount into this pot. If the total amount for the player
        exceeds the current :attr:`raised` value, sets it anew.

        Arguments:
            player_id (int): The player_id of the player posting
            amount (int): The amount to post into this pot

        """
        pass

    def get_player_amount(self, player_id: int) -> int:
        """
        Arguments:
            player_id (int): The player id
        Returns:
            int: the amount the player has bet currently for this pot.

        """
        return self.player_amounts.get(player_id, 0)

    def players_in_pot(self) -> Iterator[int]:
        """
        Returns:
            Iterator[int]: An iterator over the player player_id's that have a stake in this pot.

        """
        pass

    def collect_bets(self):
        """
        Collects all the bets players made this round and adds them to
        the total amount. Resets player betting.

        """
        pass

    def remove_player(self, player_id: int):
        """
        Removes the given player from the pot and adds their betting
        to the total amount.

        Arguments:
            player_id (int): The player id

        """
        pass

    def get_amount(self) -> int:
        """
        Returns:
            int: How many chips this pot contains not including the current round of betting.

        """

        return self.amount

    def get_total_amount(self) -> int:
        """
        Returns:
            int: How many chips this pot contains including the current round of betting.

        """

        return sum(self.player_amounts.values()) + self.get_amount()

    def split_pot(self, raised_level: int) -> Optional[Pot]:
        """
        Returns a pot with players and the overflow over the raised_level

        Arguments:
            raised_level (int): The chip count to cut off at
        Returns:
            Pot, optional: The new Pot or None if self.raised <= raised_level

        """
        pass


class GameState(Enum):
    """An enum representing the state of the game (not just one hand)"""

    RUNNING = auto()
    """The table is active and is able to play hands."""

    STOPPED = auto()
    """The table is inactive due to lack of players or lack
    of chips and unable to play hands."""


class TexasHoldEm:
    # pylint: disable=too-many-instance-attributes,stop-iteration-return

    """
    Represents a table of TexasHoldEm (tournament style).

    Instantiate this object with the buyin, big blind, small blind,
    and the number of players.

    To interact with this class, call :meth:`TexasHoldEm.start_hand` which will
    run the PREHAND phase (move/post blinds, reset pots, deal cards, etc.)

    To input an action at each stage, call :meth:`TexasHoldEm.take_action` which will
    execute the given action for the current player.

    Arguments:
        buyin (int): The buyin to register for this game.
        big_blind (int): Big blind
        small_blind (int): Small blind
        max_players (int): how many players can sit at the table, defaults to 9.
    Attributes:
        buyin (int): The buyin to register for this game.
        big_blind (int): Big blind
        small_blind (int): Small blind
        max_players (int): how many players can sit at the table, defaults to 9.
        players (List[Player]): A list of all players in the game.
        btn_loc (int): The id of the player who has the button.
        bb_loc (int): The id of the player who has the big blind.
        sb_loc (int): The id of the player who has the small blind.
        current_player (int): The id of the player who is to act.
        pots (List[Pot]): The active :class:`Pot` objects in the game.
        board (List[Card]): The communal cards that are out.
        hands (Dict[int, List[Card]]): Map from player id to their hand
        last_raise (int): The amount of the last raise (that was over the previous bet)
        raise_option (bool): If the current player has the option to raise (not taking into account
            chip count). This is usually true and is only useful in the context of WSOP 2021 Rule 96
            regarding when an all-in raise action does not trigger another round of betting.
        num_hands (int): The number of hands played so far.
        hand_phase (HandPhase): The current hand phase
        game_state (GameState): The current GameState
        hand_history (History): The history of the current hand.
        action (Tuple[ActionType, Optional[int]]) : get the last action of the game.

    """

    def __init__(self, buyin: int, big_blind: int, small_blind: int, max_players=9):
        self.buyin = buyin
        self.big_blind = big_blind
        self.small_blind = small_blind
        self.max_players = max_players

        self.players: List[Player] = list(
            Player(i, self.buyin) for i in range(max_players)
        )

        self.btn_loc = random.choice(self.players).player_id
        self.bb_loc = -1
        self.sb_loc = -1
        self.current_player = -1

        self.pots = []
        self._deck = None
        self.board = []
        self.hands = {}
        self.last_raise = 0
        self.raise_option = True

        self.num_hands = 0
        self.hand_phase = HandPhase.PREHAND
        self.game_state = GameState.RUNNING

        self._handstate_handler: Dict[
            HandPhase, Callable[[], Optional[Iterator[TexasHoldEm]]]
        ] = {
            HandPhase.PREHAND: self._prehand,
            HandPhase.PREFLOP: lambda: self._betting_round(HandPhase.PREFLOP),
            HandPhase.FLOP: lambda: self._betting_round(HandPhase.FLOP),
            HandPhase.TURN: lambda: self._betting_round(HandPhase.TURN),
            HandPhase.RIVER: lambda: self._betting_round(HandPhase.RIVER),
            HandPhase.SETTLE: self._settle,
        }

        self.hand_history: Optional[History] = None
        self._action = None, None
        self._hand_gen = None

    @property
    def action(self) -> Tuple[ActionType, Optional[int]]:
        """
        Get the last action (check, call, raise of flop).
        """
        pass

    def _prehand(self):
        """
        Handles skips, not enough chips, rotation and posting of blinds,
        dealing cards and setup for preflop.

        """
        pass

    def player_iter(
        self,
        loc: int = None,
        reverse: bool = False,
        match_states: Iterable[PlayerState] = tuple(PlayerState),
        filter_states: Iterable[PlayerState] = (),
    ) -> Iterator[int]:
        """
        Iterates through all players starting at player_id and rotating in order
        of increasing player id.

        Arguments:
            loc (int, optional): The player_id to start at, default is :attr:`current_player`.
            reverse (bool): In reverse play order, default False
            match_states (Iterable[PlayerState]): Only include players with the given states
            filter_states (Iterable[PlayerState]): Exclude players with the given states
        Returns:
            Iterator[int]: An iterator over all player ids.

        """
        if loc is None:
            loc = self.current_player

        loc = loc % self.max_players

        start, stop, step = loc, loc + self.max_players, 1
        if reverse:
            start, stop, step = stop, start, -step

        for i in range(start, stop, step):
            if (
                self.players[i % self.max_players].state not in filter_states
                and self.players[i % self.max_players].state in match_states
            ):
                yield i % self.max_players

    def in_pot_iter(self, loc: int = None, reverse: bool = False) -> Iterator[int]:
        """
        Iterates through all players with a stake in the pot (i.e. all players without
        states :obj:`~texasholdem.game.player_state.PlayerState.OUT` or
        :obj:`~texasholdem.game.player_state.PlayerState.SKIP`

        Arguments:
            loc (int, optional): The location to start at, defaults to current_player
            reverse (bool): In reverse play order, default False
        Returns:
            Iterator[int]: An iterator over players with a stake in the pot

        """
        pass

    def active_iter(self, loc: int = None, reverse: bool = False) -> Iterator[int]:
        """
        Iterates through all players that can take an action.
        i.e. players with states :obj:`~texasholdem.game.player_state.PlayerState.IN`
        or :obj:`~texasholdem.game.player_state.PlayerState.TO_CALL` (not including
        :obj:`~texasholdem.game.player_state.PlayerState.ALL_IN`).

        Arguments:
            loc (int, optional): The location to start at, defaults to current_player
            reverse (bool): In reverse play order, default False
        Returns:
            Iterator[int]: An iterator over active players who can take an action.

        """
        if loc is None:
            loc = self.current_player
        yield from self.player_iter(
            loc=loc, reverse=reverse, match_states=(PlayerState.TO_CALL, PlayerState.IN)
        )

    def _split_pot(self, pot_id: int, raised_level: int):
        """
        Splits the given pot at the given raised level, and adds players with
        excess to the new pot.

        Arguments:
            pot_id (int): The pot to split
            raised_level (int): The chip count to cut off at

        """
        pass

    def _player_post(self, player_id: int, amount: int):
        """
        Let a player post the given amount and sets the corresponding board state
        (i.e. makes other player states TO_CALL, sets ALL_IN). Also handles all
        pots (i.e. split pots).

        Arguments:
            player_id (int): The player_id of the player posting
            amount (int): The amount to post

        """
        pass

    def _get_pot(self, pot_id: int) -> Pot:
        """
        Arguments:
            pot_id (int): The id of the pot to get
        Returns:
            Pot: The pot with given id
        Raises:
            ValueError: If a pot with id pot_id does not exist.

        """
        if pot_id >= len(self.pots):
            raise ValueError(f"Pot with player_id {pot_id} does not exist.")

        return self.pots[pot_id]

    def _get_last_pot(self) -> Pot:
        """
        Returns:
            Pot: The current "active" pot

        """
        pass

    def _last_pot_id(self) -> int:
        """
        Returns:
            int: The pot player_id of the last pot.

        """
        pass

    def _is_hand_over(self) -> bool:
        """
        Returns:
            bool: True if no more actions can be taken by the remaining players.

        """
        count = 0
        for i in self.active_iter():
            if self.players[i].state == PlayerState.TO_CALL:
                return False

            if self.players[i].state == PlayerState.IN:
                count += 1

            if count > 1:
                return False
        return True

    def _settle(self):
        """
        Settles the current hand. If players are all-in, makes sure
        the board has 5 cards before settling.

        """
        pass

    def chips_to_call(self, player_id: int) -> int:
        """
        Arguments:
            player_id (int): The player id
        Returns:
            int: The amount of chips the player needs to call in all pots to play the hand.

        """
        return sum(
            self._get_pot(i).chips_to_call(player_id)
            for i in range(self.players[player_id].last_pot + 1)
        )

    def player_bet_amount(self, player_id: int) -> int:
        """
        Arguments:
            player_id (int): The player player_id
        Returns:
            int: The amount of chips the player bet this round across all pots.

        """
        return sum(
            self._get_pot(i).get_player_amount(player_id) for i in range(len(self.pots))
        )

    def chips_at_stake(self, player_id: int) -> int:
        """
        Arguments:
            player_id (int) - The player player_id
        Returns:
            int: The amount of chips the player is eligible to win

        """
        pass

    @versionadded(version="0.6.0")
    def total_to_value(self, total: Optional[int], player_id: int) -> Optional[int]:
        """
        Translates a raise phrase "raise *to* total" to the phrase
        "raise value".

        Arguments:
            total (int, optional): A total amount to raise
            player_id (int): The player who's doing the raising
        Returns:
            Optional[int]: A translation to an amount the player is raising *by*
        """
        pass

    @versionadded(version="0.6.0")
    def value_to_total(self, value: Optional[int], player_id: int) -> Optional[int]:
        """
        Translates a raise phrase "raise value" to the phrase
        "raise *to* total".

        Arguments:
            value (int, optional): An amount to raise past the previous bet
            player_id (int): The player who's doing the raising
        Returns:
            Optional[int]: A translation to an amount the player is raising *to*
        """
        if not value:
            return None
        return value + self.chips_to_call(player_id) + self.player_bet_amount(player_id)

    @versionadded(version="0.6.0")
    def min_raise(self):
        """
        Returns:
            int: The minimum amount a player can raise by.
        """
        return max(self.big_blind, self.last_raise)

    @check_raise(ValueError)
    @versionchanged(
        reason="The :code:`value` has been renamed to :code:`total` and will "
        "be redefined in 1.0.0. Currently, :code:`value` and :code:`total` "
        "mean to raise *to* the amount given. In 1.0.0, :code:`value` will "
        "mean to raise an amount more than the current bet amount.",
        version="0.6.0",
    )
    def validate_move(
        self,
        player_id: Optional[int] = None,
        action: Optional[ActionType] = None,
        value: Optional[int] = None,
        total: Optional[int] = None,
        throws: bool = False,
    ):
        # pylint: disable=unused-argument,too-many-arguments,
        # pylint: disable=too-many-branches,too-many-return-statements
        """
        Validate the potentially invalid action for the given player.

        .. note::
            :code:`value` and :code:`total` are mutually exclusive.

        Arguments:
            player_id (int, optional): The player to take action. Default current_player.
            action (int, optional): The ActionType to take
            value (int, optional): For a raise action, how much to raise *to*.
            total (int, optional): For a raise action, how much to raise *to*.
            throws (bool): If true, will throw an Exception instead if
                the move is invalid. Default False.
        Returns:
            bool: True if the move is valid, False otherwise.
        Raises:
            ValueError: If move is invalid and throws is True

        """
        pass

    @versionadded(version="0.9.0")
    def get_available_moves(self):
        """
        Returns:
            MoveIterator: A special iterator over the possible moves for the current player,
                includes attributes such as :attr:`~texasholdem.game.move.action_types` and
                :attr:`~texasholdem.game.move.raise_range`.
        """
        bet_amount = self.player_bet_amount(self.current_player)
        chips = self.players[self.current_player].chips
        min_raise = self.value_to_total(self.min_raise(), self.current_player)
        max_raise = bet_amount + chips

        possible = {action: None for action in ActionType}
        possible[ActionType.RAISE] = range(min_raise, max_raise + 1)
        del possible[ActionType.ALL_IN]

        # A player did not raise
        if self.players[self.current_player].state == PlayerState.IN:
            del possible[ActionType.CALL]

        # A player raised
        if self.players[self.current_player].state == PlayerState.TO_CALL:
            del possible[ActionType.CHECK]

        # not enough chips to raise
        if not self.raise_option:
            del possible[ActionType.RAISE]
        elif max_raise < min_raise:
            del possible[ActionType.RAISE]
            if chips > self.chips_to_call(self.current_player):
                possible[ActionType.RAISE] = range(max_raise, max_raise + 1)

        return MoveIterator(possible)

    def _take_action(self, action: ActionType, total: Optional[int] = None):
        """
        Execute the action for the current player. Assumes the move is valid.

        Arguments:
            action (ActionType): The ActionType to take
            total (int, optional): In the case of raise, how much to raise *to*

        """
        pass

    def _translate_allin(
        self, action: ActionType, total: int = None
    ) -> Tuple[ActionType, Optional[int]]:
        """
        Translates an all-in action to the appropriate action,
        either call or raise.

        """
        pass

    def _previous_all_in_sum(self) -> int:
        """
        Used for WSOP Rule 96

        Returns:
            int: The sum of the raise values of the most recent all-in raise players.
        """
        pass

    def _betting_round(self, hand_phase: HandPhase) -> Iterator[TexasHoldEm]:
        """
        Core round of the poker game. Executes actions from each active player
        until everyone "checks"

        Arguments:
            hand_phase (HandPhase): Which betting round phase to execute
        Returns:
            Iterator[TexasHoldEm]: An iterator over the intermediary game states right when
                a player is expected to take a turn.
        Raises:
            ValueError: If self.hand_state is not a valid betting round

        """
        pass

    def get_hand(self, player_id) -> List[Card]:
        """
        Arguments:
            player_id (int): The player id
        Returns:
            List[Card]: A two element list of the hand of the given player,
                if the player has not been dealt a hand, returns an empty list

        """
        return self.hands.get(player_id, [])

    def start_hand(self):
        """
        Starts a new hand. Handles :obj:`~texasholdem.game.player_state.PlayerState.SKIP`,
        not enough chips, resetting pots, rotation and posting of blinds, dealing cards, etc.

        Raises:
            ValueError: If a hand already in progress.

        """
        if self.is_hand_running():
            raise ValueError("In the middle of a hand!")

        self.hand_phase = HandPhase.PREHAND
        self._handstate_handler[self.hand_phase]()

        if self.game_state == GameState.STOPPED:
            return

        self.hand_phase = self.hand_phase.next_phase()
        self._hand_gen = self._hand_iter()

        try:
            next(self._hand_gen)
        except StopIteration:
            pass

    @versionchanged(
        reason="The :code:`value` has been renamed to :code:`total` and will "
        "be redefined in 1.0.0. Currently, :code:`value` and :code:`total` "
        "mean to raise *to* the amount given. In 1.0.0, :code:`value` will "
        "mean to raise an amount more than the current bet amount.",
        version="0.6.0",
    )
    def take_action(
        self,
        action_type: ActionType,
        value: Optional[int] = None,
        total: Optional[int] = None,
    ):
        """
        The current player takes the specified action.

        .. note::
            :code:`value` and :code:`total` are mutually exclusive.

        Arguments:
            action_type (ActionType): The action type
            value (int, optional): For a raise action, how much to raise *to*.
            total (int, optional): For a raise action, how much to raise *to*.
        Raises:
            ValueError: If no hand is running or if the move is invalid.

        """
        pass

    def _hand_iter(self) -> Iterator[TexasHoldEm]:
        """
        Returns:
            Iterator[TexasHoldEm]: A generator over every intermediate game state.
                i.e. right before every action.
        Raises:
            ValueError: If phase != PREFLOP

        """
        if self.hand_phase != HandPhase.PREFLOP:
            raise ValueError("Cannot iterate over hand: not time for PREFLOP")

        while self.is_hand_running():
            if self._is_hand_over():
                self.hand_phase = HandPhase.SETTLE

            round_iter: Optional[Iterator[TexasHoldEm]] = self._handstate_handler[
                self.hand_phase
            ]()
            if round_iter:
                yield from round_iter

            self.hand_phase = self.hand_phase.next_phase()

    def is_hand_running(self) -> bool:
        """
        Returns:
            bool: True if there is a hand running, false o/w

        """
        return self.hand_phase != HandPhase.PREHAND

    def is_game_running(self) -> bool:
        """
        Returns:
            bool: True if the game is running, false o/w

        """
        return self.game_state == GameState.RUNNING

    def export_history(
        self, path: Union[str, os.PathLike] = "./texas.pgn"
    ) -> os.PathLike:
        """
        Exports the hand history to a human-readable file. If a directory is given,
        finds a name of the form :code:`texas(n).pgn` to export to. PGN files can consequently
        be imported with :meth:`import_history()`.

        Arguments:
            path (str | os.PathLike]): The directory or file to export the history to,
                defaults to the current working directory at the file `./texas.pgn`
        Returns:
            os.PathLike: The path to the history file

        """
        pass

    @staticmethod
    def import_history(path: Union[str, os.PathLike]) -> Iterator[TexasHoldEm]:
        """
        Import a PGN file i.e. as exported from :meth:`export_history()`. Returns an
        iterator over game states as specified from the history.

        Arguments:
            path (str | os.PathLike): The PGN file to import from
        Returns:
            Iterator[TexasHoldEm]: An iterator over game states such that
                the next hand will play exactly like from the history.
        Raises:
            HistoryImportError: If the file given does not exist or if the file is invalid

        """
        pass

    @staticmethod
    def _import_history(history: History) -> Iterator[TexasHoldEm]:
        """
        Arguments:
            history (History): The History file to import from
        Returns:
            Iterator[TexasHoldEm]: An iterator over game states such that
                the next hand will play exactly like from the history.
        Raises:
            HistoryImportError: If there was an error running the history.

        """
        pass

    def copy(self, shuffle: bool = True):
        """
        Arguments:
            shuffle (bool): Shuffle the deck, defaults to true.
        Returns:
            TexasHoldEm: A copy of the game.

        """
        pass

    def __copy__(self):
        return self.copy(shuffle=False)

    def __deepcopy__(self, memodict: dict = None):
        memodict = memodict if memodict else {}
        return self.copy(shuffle=False)
